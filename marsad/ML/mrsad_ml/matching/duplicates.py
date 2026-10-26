"""One face, one identity: how close a new enrollment photo is to another student's face.

Enrollment compares every new photo with every other student enrolled in the same university
under the same model (the backend's pgvector search, each student's best photo) and puts the
closest into tiers, using the platform's own thresholds:

* `same_photo` — the identical file (its SHA-256), or similarity >= `same_image`: the same
  photograph, or a copy of it. Two people never share a photograph, so nothing overrides it.
* `likely_same_person` — similarity >= `accept` (MATCH_ACCEPT), the score at which attendance
  itself treats two faces as one person. Blocked unless a director confirms the two are
  different people (twins), with a reason.
* `possible_match` — similarity >= `review` (MATCH_REVIEW). Allowed once the director confirms
  "this is a different person".
* `none` — below that: no friction.

A tier is a suggestion to a human, never a verdict. The stock model cannot reliably tell
identical twins apart, which is why the second tier has a human override and why attendance
sends a confirmed pair's close calls to the instructor (`decision.review_confirmed_twins`).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

DuplicateTier = Literal["same_photo", "likely_same_person", "possible_match", "none"]

#: Least to most severe.
TIER_ORDER: tuple[DuplicateTier, ...] = ("none", "possible_match", "likely_same_person", "same_photo")


@dataclass(frozen=True)
class DuplicateThresholds:
    """Cosine similarities. `accept` and `review` are the matcher's own MATCH_ACCEPT/MATCH_REVIEW."""

    same_image: float
    accept: float
    review: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.review <= self.accept <= self.same_image <= 1.0:
            raise ValueError("thresholds must satisfy 0 <= review <= accept <= same_image <= 1")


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
