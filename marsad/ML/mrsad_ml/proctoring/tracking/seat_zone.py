"""Where one student is sitting, in one camera's frame (decision D1).

A zone is anchored when recognition places a student in a person box; later recognitions
re-confirm it, smoothed so a small movement nudges the zone instead of teleporting it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from mrsad_ml.proctoring.config.seat_config import SeatConfig
from mrsad_ml.proctoring.domain.box_geometry import Box


@dataclass
class SeatZone:
    """Where one student is sitting, in one camera's frame."""

    student_id: uuid.UUID
    camera_id: str
    box: Box
    first_seen: datetime
    last_confirmed: datetime
    #: How many times recognition has re-confirmed this seat. A zone confirmed repeatedly is
    #: worth more than one anchored on a single lucky frame.
    confirmations: int = 1

    def smooth_towards(self, box: Box, weight: float = SeatConfig.smoothing) -> None:
        self.box = tuple(  # type: ignore[assignment]
            current + (observed - current) * weight
            for current, observed in zip(self.box, box, strict=True)
        )

    def contains_point(self, point: tuple[float, float]) -> bool:
        x, y = point
        return self.box[0] <= x <= self.box[2] and self.box[1] <= y <= self.box[3]
