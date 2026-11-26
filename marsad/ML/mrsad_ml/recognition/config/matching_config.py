from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Combine = Literal["max", "mean", "centroid"]


@dataclass(frozen=True)
class MatchingConfig:
    accept: float = 0.47
    review: float = 0.39
    margin: float = 0.05
    combine: Combine = "max"


DECISION_CANDIDATES = 2
