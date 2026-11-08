"""What the watcher reports for one frame: the events that opened, the ones that closed, and how
many conditions are being watched without being long enough yet.
"""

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
    #: How long the condition had already held when it opened.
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
    #: Conditions being watched but not yet long enough to count.
    pending: int = 0
