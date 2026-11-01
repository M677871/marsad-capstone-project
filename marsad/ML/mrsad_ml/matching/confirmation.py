"""Deciding when a face seen on camera becomes an attendance mark (plan §9.2, D-ML-2).

Pure logic: no database, no model, no clock of its own. Every function takes the time it should
treat as "now", so the whole thing is testable with a frozen clock and reproducible frame
sequences.

The rule, in one line: **K accepts inside a T-second window before anyone is marked present.**

Why not mark on the first good frame — a single frame is one guess from a model that is right
about 93% of the time on still photographs and will do worse on a moving classroom. Requiring
several sightings in a short window turns "the model was confident once" into "this person was
actually sitting there", and it costs nothing, because a student present for a lecture will be
seen hundreds of times.

Three outcomes come out of a frame, per detected face:
  * **accept**  — good enough, and clearly ahead of the runner-up. Counts toward K.
  * **review**  — plausible. Never marks anyone; it becomes a suggestion for the instructor.
  * **reject**  — nothing at all.
"""

from __future__ import annotations

import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from mrsad_ml.config import ConfirmationConfig
from mrsad_ml.matching.decision import Candidate, MatchDecision, Thresholds, decide

Outcome = Literal["marked", "counting", "suggested", "ignored", "already_present"]


@dataclass(frozen=True)
class Sighting:
    """What one face in one frame turned into."""

    student_id: uuid.UUID | None
    similarity: float
    outcome: Outcome
    #: How many accepts this student now has inside the window (only meaningful while counting).
    confirmations: int = 0
    #: Set when `outcome == "marked"`: the confidence to store on the attendance row.
    confidence: float | None = None


@dataclass
class _Window:
    """One student's recent accepts, oldest first."""

    hits: deque[tuple[datetime, float]] = field(default_factory=deque)

    def add(self, now: datetime, similarity: float, window: timedelta) -> int:
        self.hits.append((now, similarity))
        self.prune(now, window)
        return len(self.hits)

    def prune(self, now: datetime, window: timedelta) -> None:
        cutoff = now - window
        while self.hits and self.hits[0][0] < cutoff:
            self.hits.popleft()

    @property
    def best(self) -> float:
        return max((similarity for _, similarity in self.hits), default=0.0)


class AttendanceTracker:
    """Per-session state: who has been marked, and who is partway there.

    Lives in the API process, one per active attendance session — the inference workers stay
    stateless. It is not persisted: a restart loses the partial counts, which is harmless
    because the students are still in the room and will be counted again within seconds.
    """

    def __init__(
        self,
        thresholds: Thresholds,
        *,
        confirm_k: int = ConfirmationConfig.confirm_k,
        window_seconds: float = ConfirmationConfig.window_seconds,
        already_present: set[uuid.UUID] | None = None,
    ) -> None:
        if confirm_k < 1:
            raise ValueError("confirm_k must be at least 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.thresholds = thresholds
        self.confirm_k = confirm_k
        self.window = timedelta(seconds=window_seconds)
        self._windows: dict[uuid.UUID, _Window] = {}
        self._marked: set[uuid.UUID] = set(already_present or ())

    @property
    def marked(self) -> frozenset[uuid.UUID]:
        return frozenset(self._marked)

    def confirmations(self, student_id: uuid.UUID, *, now: datetime) -> int:
        window = self._windows.get(student_id)
        if window is None:
            return 0
        window.prune(now, self.window)
        return len(window.hits)

    def observe(self, candidates: list[Candidate], *, now: datetime) -> Sighting:
        """Feed one detected face's candidate scores; get back what it means."""
        return self._from_decision(decide(candidates, self.thresholds), now=now)

    def observe_decision(self, decision: MatchDecision, *, now: datetime) -> Sighting:
        """Same, when the decision was already computed (the serving path does it in one place)."""
        return self._from_decision(decision, now=now)

    def _from_decision(self, decision: MatchDecision, *, now: datetime) -> Sighting:
        student_id = decision.student_id

        if decision.outcome == "reject" or student_id is None:
            return Sighting(None, decision.similarity, "ignored")

        if student_id in self._marked:
            # Already present. Seeing them again is expected and means nothing new: attendance
            # is not a head-count, and re-marking would only churn the UI.
            return Sighting(student_id, decision.similarity, "already_present")

        if decision.outcome == "review":
            # Never counts toward K — a suggestion is the instructor's to accept.
            return Sighting(student_id, decision.similarity, "suggested")

        window = self._windows.setdefault(student_id, _Window())
        confirmations = window.add(now, decision.similarity, self.window)
        if confirmations < self.confirm_k:
            return Sighting(student_id, decision.similarity, "counting", confirmations)

        self._marked.add(student_id)
        # The best sighting in the window, not the last: the stored confidence should describe
        # the evidence at its clearest, and it is what an instructor reviews.
        confidence = window.best
        del self._windows[student_id]
        return Sighting(student_id, decision.similarity, "marked", confirmations, confidence)

    def mark_externally(self, student_id: uuid.UUID) -> None:
        """Record that a human marked this student, so the camera stops counting them."""
        self._marked.add(student_id)
        self._windows.pop(student_id, None)

    def unmark_externally(self, student_id: uuid.UUID) -> None:
        """A human removed the mark; the camera may count them again from scratch."""
        self._marked.discard(student_id)
        self._windows.pop(student_id, None)
