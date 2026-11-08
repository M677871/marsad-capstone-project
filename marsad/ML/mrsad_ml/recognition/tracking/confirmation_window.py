"""One student's recent accepts inside the K-of-T window, oldest first."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass
class ConfirmationWindow:
    """One student's recent accepts, oldest first."""

    hits: deque[tuple[datetime, float]] = field(default_factory=deque)

    def add(self, now: datetime, similarity: float, window: timedelta) -> int:
        self.hits.append((now, similarity))
        self.prune(now, window)
        return len(self.hits)

    def prune(self, now: datetime, window: timedelta) -> None:
        cutoff = now - window
        while self.hits and self.hits[0][0] < cutoff:
            self.hits.popleft()

    @property
    def best(self) -> float:
        return max((similarity for _, similarity in self.hits), default=0.0)
