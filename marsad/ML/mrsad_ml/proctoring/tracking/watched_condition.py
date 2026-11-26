from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class WatchedCondition:
    """One (seat, type) pair being watched."""

    started_at: datetime
    last_seen: datetime
    best_confidence: float
    opened: bool = False
    frames: int = 1
