"""The tiers of one face, one identity at enrollment, least to most severe."""

from __future__ import annotations

from typing import Literal

DuplicateTier = Literal["same_photo", "likely_same_person", "possible_match", "none"]

#: Least to most severe.
TIER_ORDER: tuple[DuplicateTier, ...] = (
    "none",
    "possible_match",
    "likely_same_person",
    "same_photo",
)
