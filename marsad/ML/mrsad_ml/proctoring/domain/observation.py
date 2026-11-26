from __future__ import annotations

import uuid
from dataclasses import dataclass

from mrsad_ml.proctoring.domain.event_types import EventType


@dataclass(frozen=True)
class Observation:
    """What one frame said about one seat."""

    student_id: uuid.UUID | None
    event_type: EventType
    confidence: float
    camera_box: tuple[float, float, float, float] | None = None
