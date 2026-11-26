from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DuplicateConfig:
    same_image_similarity: float = 0.97
    likely_similarity: float | None = None
    possible_similarity: float | None = None
    twin_review_margin: float = 0.10
