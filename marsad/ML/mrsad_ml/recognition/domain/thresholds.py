from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Thresholds:
    """Calibrated in Phase 5 from the aligned LFW evaluation (docs/ml.md)."""

    accept: float
    review: float
    margin: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.review <= self.accept <= 1.0:
            raise ValueError("thresholds must satisfy 0 <= review <= accept <= 1")
        if self.margin < 0.0:
            raise ValueError("margin must not be negative")
