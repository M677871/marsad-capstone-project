from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from mrsad_ml.recognition.config.confirmation_config import ConfirmationConfig
from mrsad_ml.recognition.domain.candidate import Candidate
from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.sighting import Sighting
from mrsad_ml.recognition.domain.thresholds import Thresholds
from mrsad_ml.recognition.rules.match_rule import decide
from mrsad_ml.recognition.tracking.confirmation_window import ConfirmationWindow


class AttendanceTracker:
    """Per-session state: who has been marked, and who is partway there."""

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
        self._windows: dict[uuid.UUID, ConfirmationWindow] = {}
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
            return Sighting(student_id, decision.similarity, "already_present")

        if decision.outcome == "review":
            return Sighting(student_id, decision.similarity, "suggested")

        window = self._windows.setdefault(student_id, ConfirmationWindow())
        confirmations = window.add(now, decision.similarity, self.window)
        if confirmations < self.confirm_k:
            return Sighting(student_id, decision.similarity, "counting", confirmations)

        self._marked.add(student_id)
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
