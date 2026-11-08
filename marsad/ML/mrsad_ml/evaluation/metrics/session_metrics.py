"""K-of-T sessions: each roster student, then one outsider per roster, in front of the camera."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import numpy as np

from mrsad_ml.evaluation.metrics.enrollment_gallery import Enrolled
from mrsad_ml.evaluation.metrics.roster_candidates import candidates_for
from mrsad_ml.recognition.config.matching_config import Combine
from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.thresholds import Thresholds
from mrsad_ml.recognition.rules.match_rule import decide
from mrsad_ml.recognition.tracking.attendance_tracker import AttendanceTracker


def sessions(
    vectors: np.ndarray,
    mask: np.ndarray,
    rosters: Sequence[tuple[list[Enrolled], list[int]]],
    identities: Sequence[str],
    thresholds: Thresholds,
    *,
    confirm_k: int,
    window_seconds: float,
    fps: float = 5.0,
    seconds: float = 60.0,
    limit: int = 2,
    seed: int = 2026,
    combine: Combine = "max",
) -> dict[str, object]:
    """Each roster student, then one outsider per roster, in front of the camera for `seconds`.

    Every frame is one of the person's own photos, drawn at random, decided by `decide` and fed
    to the platform's `AttendanceTracker`. Records how long marking takes, how often the wrong
    student is marked, and how often an outsider gets marked as somebody.
    """
    rng = np.random.default_rng(seed)
    start = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
    frames = int(seconds * fps)
    marked_times: list[float] = []
    never_marked = wrong_marked = students = 0
    outsider_runs = outsider_marked = 0
    decisions: dict[tuple[int, int], MatchDecision] = {}
    photos_of: dict[str, list[int]] = {}
    for index, name in enumerate(identities):
        if mask[index]:
            photos_of.setdefault(name, []).append(index)

    def decided(roster_index: int, roster: list[Enrolled], query: int) -> MatchDecision:
        key = (roster_index, query)
        if key not in decisions:
            decisions[key] = decide(
                candidates_for(vectors[query], roster, vectors, limit, combine), thresholds
            )
        return decisions[key]

    for roster_index, (roster, unknown) in enumerate(rosters):
        for student in roster:
            students += 1
            tracker = AttendanceTracker(
                thresholds, confirm_k=confirm_k, window_seconds=window_seconds
            )
            outcome = None
            for frame in range(frames):
                query = int(rng.choice(student.queries))
                sighting = tracker.observe_decision(
                    decided(roster_index, roster, query), now=start + timedelta(seconds=frame / fps)
                )
                if sighting.outcome == "marked":
                    outcome = (frame / fps, sighting.student_id)
                    break
            if outcome is None:
                never_marked += 1
            elif outcome[1] != student.student_id:
                wrong_marked += 1
            else:
                marked_times.append(outcome[0])

        # One outsider per roster: a stranger (one photo), or an off-roster person (all of theirs).
        photos = photos_of[identities[unknown[0]]]
        tracker = AttendanceTracker(thresholds, confirm_k=confirm_k, window_seconds=window_seconds)
        outsider_runs += 1
        for frame in range(frames):
            query = int(rng.choice(photos))
            sighting = tracker.observe_decision(
                decided(roster_index, roster, query), now=start + timedelta(seconds=frame / fps)
            )
            if sighting.outcome == "marked":
                outsider_marked += 1
                break

    times = np.asarray(marked_times) if marked_times else np.asarray([np.nan])
    return {
        "students": students,
        "marked_correctly": len(marked_times),
        "marked_as_someone_else": wrong_marked,
        "not_marked_in_60s": never_marked,
        "seconds_to_mark_median": float(np.nanmedian(times)),
        "seconds_to_mark_p95": float(np.nanpercentile(times, 95)),
        "outsider_sessions": outsider_runs,
        "outsiders_marked_as_a_student": outsider_marked,
    }
