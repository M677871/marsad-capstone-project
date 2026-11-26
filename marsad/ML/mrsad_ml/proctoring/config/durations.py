from __future__ import annotations

from dataclasses import dataclass

from mrsad_ml.proctoring.domain.event_types import (
    FACE_NOT_VISIBLE,
    MULTIPLE_PERSONS,
    PHONE_DETECTED,
    EventType,
)


@dataclass(frozen=True)
class Durations:
    """How long each condition must hold before it is worth telling anyone."""

    face_not_visible: float = 25.0
    multiple_persons: float = 6.0
    phone_detected: float = 3.0
    cooldown: float = 60.0

    def for_type(self, event_type: EventType) -> float:
        return {
            FACE_NOT_VISIBLE: self.face_not_visible,
            MULTIPLE_PERSONS: self.multiple_persons,
            PHONE_DETECTED: self.phone_detected,
        }[event_type]
