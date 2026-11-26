from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

MatchOutcome = Literal["accept", "review", "reject"]


@dataclass(frozen=True)
class MatchDecision:
    outcome: MatchOutcome
    student_id: uuid.UUID | None
    similarity: float
    runner_up: float | None
    ambiguous: bool = False
