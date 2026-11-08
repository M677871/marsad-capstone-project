"""The IoU person tracker, and the `min_hits` option (off)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TrackerConfig:
    """The IoU person tracker."""

    iou_threshold: float = 0.3
    #: Frames a track survives without a matching box.
    max_misses: int = 5
    #: An option, off (1): a person counts in the seat checks only once their track has been
    #: matched in this many frames, so a one-frame false detection never counts. P-TRACK.
    min_hits: int = 1
