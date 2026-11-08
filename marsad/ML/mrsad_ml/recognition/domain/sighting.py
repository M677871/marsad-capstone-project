"""What one face in one frame turned into, for K-of-T: marked, counting, suggested, ignored or
already present.
"""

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
    #: How many accepts this student now has inside the window (only meaningful while counting).
    confirmations: int = 0
    #: Set when `outcome == "marked"`: the confidence to store on the attendance row.
    confidence: float | None = None
