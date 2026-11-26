from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TrackerConfig:
    """The IoU person tracker."""

    iou_threshold: float = 0.3
    max_misses: int = 5
    min_hits: int = 1
