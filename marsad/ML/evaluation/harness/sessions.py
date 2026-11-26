from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np

from harness.rosters import Policy, RosterSet, decide_faces, enrollment_block
from mrsad_ml import AttendanceTracker, MatchDecision

START = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)


@dataclass
class SessionRecords:
    """One row per session."""

    kind: np.ndarray
    cluster: list[str]
    marked: np.ndarray
    correct: np.ndarray
    wrong: np.ndarray
    seconds: np.ndarray


def _sit(
    photos: Sequence[int],
    decided: dict[int, MatchDecision],
    rng: np.random.Generator,
    *,
    policy: Policy,
    frames: int,
    fps: float,
    confirm_k: int,
    window_seconds: float,
) -> tuple[float, MatchDecision | None]:
    tracker = AttendanceTracker(policy.thresholds, confirm_k=confirm_k, window_seconds=window_seconds)
    for frame in range(frames):
        decision = decided.get(int(photos[int(rng.integers(len(photos)))]))
        if decision is None:
            continue
        sighting = tracker.observe_decision(decision, now=START + timedelta(seconds=frame / fps))
        if sighting.outcome == "marked":
            return frame / fps, decision
    return float("nan"), None


def run_sessions(
    policy: Policy,
    rosters: RosterSet,
    vectors: np.ndarray,
    found: np.ndarray,
    photos_of: dict[str, Sequence[int]],
    *,
    confirm_k: int,
    window_seconds: float,
    fps: float,
    seconds: float = 60.0,
    roster_limit: int = 100,
    outsiders: int = 10,
    seed: int = 2026,
) -> SessionRecords:
    frames = int(seconds * fps)
    kind: list[int] = []
    cluster: list[str] = []
    marked: list[bool] = []
    correct: list[bool] = []
    wrong: list[bool] = []
    when: list[float] = []
    identities = rosters.identities
    sitting = {
        "policy": policy,
        "frames": frames,
        "fps": fps,
        "confirm_k": confirm_k,
        "window_seconds": window_seconds,
    }

    for r in range(min(roster_limit, len(rosters.rosters))):
        students = [rosters.students[p] for p in rosters.rosters[r]]
        ids = [student.student_id for student in students]
        visitors: list[str] = []
        for image in rosters.unknown[r]:
            name = identities[int(image)]
            if name not in visitors:
                visitors.append(name)
            if len(visitors) >= outsiders:
                break
        wanted = sorted(
            {int(q) for s in students for q in s.queries}
            | {int(p) for name in visitors for p in photos_of[name]}
        )
        usable = [image for image in wanted if found[image]]
        decided: dict[int, MatchDecision] = {}
        if usable:
            decisions, _ = decide_faces(policy, enrollment_block(vectors, students), ids, vectors[usable])
            decided = dict(zip(usable, decisions, strict=True))

        for position, student in enumerate(students):
            at, decision = _sit(
                student.queries, decided, np.random.default_rng([seed, r, position]), **sitting
            )
            kind.append(0)
            cluster.append(student.name)
            hit = decision is not None
            marked.append(hit)
            correct.append(hit and decision.student_id == ids[position])  # type: ignore[union-attr]
            wrong.append(hit and decision.student_id != ids[position])  # type: ignore[union-attr]
            when.append(at)

        for number, name in enumerate(visitors):
            at, decision = _sit(
                photos_of[name], decided, np.random.default_rng([seed, r, 1000 + number]), **sitting
            )
            kind.append(1)
            cluster.append(name)
            marked.append(decision is not None)
            correct.append(False)
            wrong.append(False)
            when.append(at)

    return SessionRecords(
        kind=np.asarray(kind, dtype=np.int8),
        cluster=cluster,
        marked=np.asarray(marked, dtype=bool),
        correct=np.asarray(correct, dtype=bool),
        wrong=np.asarray(wrong, dtype=bool),
        seconds=np.asarray(when, dtype=np.float64),
    )
