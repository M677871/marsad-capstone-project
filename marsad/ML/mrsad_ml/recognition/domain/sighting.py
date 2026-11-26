from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

SightingOutcome = Literal["marked", "counting", "suggested", "ignored", "already_present"]


@dataclass(frozen=True)
class Sighting:
    """What one face in one frame turned into."""

    student_id: uuid.UUID | None
    similarity: float
    outcome: SightingOutcome
    confirmations: int = 0
    confidence: float | None = None
