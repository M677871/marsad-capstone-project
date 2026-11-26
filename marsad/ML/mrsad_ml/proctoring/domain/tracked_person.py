from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mrsad_ml.proctoring.domain.box_geometry import Box


@dataclass
class TrackedPerson:
    track_id: int
    box: Box
    last_seen: datetime
    misses: int = 0
    hits: int = 1
