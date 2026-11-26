from __future__ import annotations

from typing import Literal

DuplicateTier = Literal["same_photo", "likely_same_person", "possible_match", "none"]

TIER_ORDER: tuple[DuplicateTier, ...] = (
    "none",
    "possible_match",
    "likely_same_person",
    "same_photo",
)
