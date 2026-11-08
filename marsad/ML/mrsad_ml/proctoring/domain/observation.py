"""What one frame said about one seat: a student (or none), a condition and its confidence."""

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
    #: Set when the detection could not be tied to a seat; stored on the event for the reviewer.
    camera_box: tuple[float, float, float, float] | None = None
