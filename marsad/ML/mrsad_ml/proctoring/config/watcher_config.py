from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WatcherConfig:
    gap_tolerance: float = 5.0
    clear_after: float | None = None
