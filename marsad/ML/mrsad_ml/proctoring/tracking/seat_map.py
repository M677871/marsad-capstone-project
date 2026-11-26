from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mrsad_ml.proctoring.config.seat_config import SeatConfig
from mrsad_ml.proctoring.domain.box_geometry import Box, containment
from mrsad_ml.proctoring.tracking.seat_zone import SeatZone


@dataclass
class SeatMap:
    """Every seat zone this camera knows about."""

    camera_id: str
    overlap_threshold: float = SeatConfig.overlap
    smoothing: float = SeatConfig.smoothing
    zones: dict[uuid.UUID, SeatZone] = field(default_factory=dict)

    def anchor(self, student_id: uuid.UUID, box: Box, *, now: datetime) -> SeatZone:
        """Recognition placed this student in this box: create or re-confirm their seat."""
        existing = self.zones.get(student_id)
        if existing is None:
            zone = SeatZone(
                student_id=student_id,
                camera_id=self.camera_id,
                box=box,
                first_seen=now,
                last_confirmed=now,
            )
            self.zones[student_id] = zone
            return zone
        if containment(box, existing.box) < self.overlap_threshold:
            existing.box = box
        else:
            existing.smooth_towards(box, self.smoothing)
        existing.last_confirmed = now
        existing.confirmations += 1
        return existing

    def zone_for(self, box: Box) -> SeatZone | None:
        """Which seat this box belongs to, if any."""
        best: SeatZone | None = None
        best_overlap = self.overlap_threshold
        for zone in self.zones.values():
            overlap = containment(box, zone.box)
            if overlap >= best_overlap:
                best, best_overlap = zone, overlap
        return best

    def zones_touching(self, box: Box) -> list[SeatZone]:
        return [
            zone
            for zone in self.zones.values()
            if containment(box, zone.box) >= self.overlap_threshold
        ]

    def people_in(self, zone: SeatZone, person_boxes: list[Box]) -> list[Box]:
        return [box for box in person_boxes if containment(box, zone.box) >= self.overlap_threshold]

    def stale(self, *, now: datetime, after: timedelta) -> list[SeatZone]:
        """Zones nobody has re-confirmed for a while."""
        return [zone for zone in self.zones.values() if now - zone.last_confirmed > after]
