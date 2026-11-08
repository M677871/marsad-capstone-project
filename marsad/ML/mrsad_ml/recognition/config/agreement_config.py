"""Two-photo agreement: whether a face must match two of a student's photos, not one."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgreementConfig:
    """Two-photo agreement (rules/photo_agreement.py; docs/ML_PIPELINE.md, R-AGREE).

    The best student is still found by `MatchingConfig.combine`. With this on, the mean of that
    student's two best enrollment photos must clear the same two thresholds as the score itself
    (MATCH_ACCEPT and MATCH_REVIEW), so it adds no number of its own. The backend's
    MATCH_TWO_PHOTO_AGREEMENT carries the same default (a test pins them together).

    On by default since 2026-11-02: on the held-out TEST set it cut unknown faces auto-accepted
    as a roster student from 15.9% to 10.5% with no genuine accept lost (docs/ML_PIPELINE.md).
    """

    enabled: bool = True
