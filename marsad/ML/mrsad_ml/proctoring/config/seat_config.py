from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeatConfig:
    """Seat-zone geometry (decision D1)."""

    overlap: float = 0.35
    smoothing: float = 0.25
    face_in_person: float = 0.5
    exclusive: bool = False


UNSCORED_PERSON_CONFIDENCE = 0.5
