from __future__ import annotations

from collections.abc import Iterable

from mrsad_ml.recognition.domain.duplicate_thresholds import DuplicateThresholds
from mrsad_ml.recognition.domain.duplicate_tiers import TIER_ORDER, DuplicateTier


def duplicate_tier(
    similarity: float, thresholds: DuplicateThresholds, *, same_file: bool = False
) -> DuplicateTier:
    """The tier of one other student's best match against the new photos."""
    if same_file or similarity >= thresholds.same_image:
        return "same_photo"
    if similarity >= thresholds.accept:
        return "likely_same_person"
    if similarity >= thresholds.review:
        return "possible_match"
    return "none"


def most_severe(tiers: Iterable[DuplicateTier]) -> DuplicateTier:
    """The worst tier among several matches; `none` when there are none."""
    return max(tiers, key=TIER_ORDER.index, default="none")
