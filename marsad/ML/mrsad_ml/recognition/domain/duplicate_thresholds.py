from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DuplicateThresholds:
    """Cosine similarities."""

    same_image: float
    accept: float
    review: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.review <= self.accept <= self.same_image <= 1.0:
            raise ValueError("thresholds must satisfy 0 <= review <= accept <= same_image <= 1")
