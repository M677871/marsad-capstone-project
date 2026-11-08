"""One person box followed across frames by the person tracker."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mrsad_ml.proctoring.domain.box_geometry import Box


@dataclass
class TrackedPerson:
    """One person box followed across frames, so "two people in a seat" means two bodies rather
    than one body detected twice."""

    track_id: int
    box: Box
    last_seen: datetime
    misses: int = 0
    #: Frames this track has been matched in, its first included.
    hits: int = 1
