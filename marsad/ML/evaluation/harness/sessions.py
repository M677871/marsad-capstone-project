"""K-of-T sessions with the platform's own `AttendanceTracker`, at a chosen frame rate.

Each roster student sits in front of the camera for `seconds`; every frame shows one of their
query photos drawn at random (seeded), decided against the roster by the policy under test, and
fed to `AttendanceTracker` with the platform's K and window. Then `outsiders` people who are not
on the roster do the same with their own photos (a stranger has one photo, so every frame is that
photo: the fully correlated case a real unknown face is closest to).

Two frame rates matter. The legacy 5 fps of the 2026-10-14 harness, and the rate the live page
really delivers: it sends the next frame 400 ms after each acknowledgement
(`frontend/src/shared/api/ws.js`), so fps = 1 / (0.4 s + the cost of one frame).

What LFW sessions cannot show (docs/ML_PIPELINE.md, R-TEMPORAL): consecutive video frames of one
face are far more alike than a person's press photos, so time-to-mark here is a lower bound on
the work K-of-T does, and an outsider's photos stand in for frames.
"""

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

    kind: np.ndarray  # 0 student, 1 outsider
    cluster: list[str]
    marked: np.ndarray  # a student was marked (for an outsider: anyone was)
    correct: np.ndarray  # students: marked as themselves
    wrong: np.ndarray  # students: marked as somebody else
    seconds: np.ndarray  # time to the mark (NaN if none)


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
    """One person in front of the camera: (seconds to the mark, the marking decision) or (NaN, None)."""
    tracker = AttendanceTracker(policy.thresholds, confirm_k=confirm_k, window_seconds=window_seconds)
    for frame in range(frames):
        decision = decided.get(int(photos[int(rng.integers(len(photos)))]))
        if decision is None:  # no face in this frame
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
        # Every photo this roster's sessions can show, decided in one batch.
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
            # One generator per session, so every policy sees the same frames in the same order.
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
