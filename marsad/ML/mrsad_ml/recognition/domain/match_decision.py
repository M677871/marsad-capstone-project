"""The identity decision for one face: accept, review or reject, with the scores behind it."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

MatchOutcome = Literal["accept", "review", "reject"]


@dataclass(frozen=True)
class MatchDecision:
    outcome: MatchOutcome
    #: The student the score belongs to. Set for accept and review, None for reject.
    student_id: uuid.UUID | None
    similarity: float
    runner_up: float | None
    #: Set when a score cleared `accept` but the runner-up was too close to separate them.
    ambiguous: bool = False
