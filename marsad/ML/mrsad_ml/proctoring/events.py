"""The three kinds of proctoring event (spec §4.5), as one closed set of names."""

from __future__ import annotations

from typing import Literal

EventType = Literal["face_not_visible", "multiple_persons", "phone_detected"]

FACE_NOT_VISIBLE: EventType = "face_not_visible"
MULTIPLE_PERSONS: EventType = "multiple_persons"
PHONE_DETECTED: EventType = "phone_detected"

ALL_TYPES: tuple[EventType, ...] = (FACE_NOT_VISIBLE, MULTIPLE_PERSONS, PHONE_DETECTED)
