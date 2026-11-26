from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from mrsad_ml.proctoring.domain.event_types import EventType


@dataclass(frozen=True)
class EventOpened:
    student_id: uuid.UUID | None
    event_type: EventType
    confidence: float
    started_at: datetime
    held_seconds: float


@dataclass(frozen=True)
class EventClosed:
    student_id: uuid.UUID | None
    event_type: EventType
    ended_at: datetime


@dataclass(frozen=True)
class FrameOutcome:
    opened: list[EventOpened] = field(default_factory=list)
    closed: list[EventClosed] = field(default_factory=list)
    pending: int = 0
