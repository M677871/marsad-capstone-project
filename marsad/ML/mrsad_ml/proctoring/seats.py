"""Seat zones: tying a person in the room to the student sitting there (decision D1).

A shared room camera sees a row of people, not one face at a time. Recognition tells us *who*
is in a box; this module remembers *where* they were sitting, so a phone appearing a moment
later can be attributed to a person rather than to a rectangle.

How a zone comes to exist:

1. during pre-attendance, a face is recognised inside a person box;
2. that box becomes the student's **seat zone**;
3. later person boxes that overlap the zone update it, smoothed so a small movement nudges the
   zone instead of teleporting it;
4. a later recognition of the same student re-confirms and re-anchors it.

Zones are per camera. Two cameras looking at the same room produce two zones for one student,
which is correct: each is a position in that camera's frame. Merging their *events* is the
caller's job, not this module's.

Pure geometry and bookkeeping — no model, no clock of its own, no database.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mrsad_ml.config import SeatConfig
from mrsad_ml.proctoring.geometry import Box, containment

#: The defaults, kept in config with the reasons for them.
DEFAULT_OVERLAP = SeatConfig.overlap
DEFAULT_SMOOTHING = SeatConfig.smoothing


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

    def smooth_towards(self, box: Box, weight: float = DEFAULT_SMOOTHING) -> None:
        self.box = tuple(  # type: ignore[assignment]
            current + (observed - current) * weight
            for current, observed in zip(self.box, box, strict=True)
        )

    def contains_point(self, point: tuple[float, float]) -> bool:
        x, y = point
        return self.box[0] <= x <= self.box[2] and self.box[1] <= y <= self.box[3]


@dataclass
class SeatMap:
    """Every seat zone this camera knows about."""

    camera_id: str
    overlap_threshold: float = DEFAULT_OVERLAP
    smoothing: float = DEFAULT_SMOOTHING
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
        # A student who got up and sat somewhere else should follow, not be averaged with where
        # they used to be.
        if containment(box, existing.box) < self.overlap_threshold:
            existing.box = box
        else:
            existing.smooth_towards(box, self.smoothing)
        existing.last_confirmed = now
        existing.confirmations += 1
        return existing

    def zone_for(self, box: Box) -> SeatZone | None:
        """Which seat this box belongs to, if any. The best overlap wins."""
        best: SeatZone | None = None
        best_overlap = self.overlap_threshold
        for zone in self.zones.values():
            overlap = containment(box, zone.box)
            if overlap >= best_overlap:
                best, best_overlap = zone, overlap
        return best

    def zones_touching(self, box: Box) -> list[SeatZone]:
        """Every seat this box overlaps — a phone between two people belongs to both until a
        human decides otherwise."""
        return [
            zone
            for zone in self.zones.values()
            if containment(box, zone.box) >= self.overlap_threshold
        ]

    def people_in(self, zone: SeatZone, person_boxes: list[Box]) -> list[Box]:
        return [box for box in person_boxes if containment(box, zone.box) >= self.overlap_threshold]

    def stale(self, *, now: datetime, after: timedelta) -> list[SeatZone]:
        """Zones nobody has re-confirmed for a while. Kept, not deleted: a student who is
        briefly out of frame has not left the exam."""
        return [zone for zone in self.zones.values() if now - zone.last_confirmed > after]
