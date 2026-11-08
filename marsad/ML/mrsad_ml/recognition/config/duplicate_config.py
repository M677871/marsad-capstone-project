"""One face, one identity: the duplicate tiers at enrollment and the twin rule in attendance."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DuplicateConfig:
    """One face, one identity at enrollment (rules/duplicate_rule.py), and the twin rule in
    attendance (rules/twin_rule.py, `review_confirmed_twins`). The backend's
    DUPLICATE_SAME_IMAGE_SIMILARITY and TWIN_REVIEW_MARGIN carry the same defaults (a test pins
    them together). Tiers 2 and 3 reuse `MatchingConfig.accept` and `.review`."""

    #: At or above: the same photograph (or a copy of it) — blocked, with no override.
    same_image_similarity: float = 0.97
    #: Tier 2 ("likely the same person") and tier 3 ("possible match"). None reuses the matcher's
    #: MATCH_ACCEPT and MATCH_REVIEW, as specified; those were tuned for one face against a
    #: 30-student roster, and against a whole university they flag far more different people
    #: (docs/ARCHITECTURE.md §5.9 has the measurements), so the team sets these on purpose.
    likely_similarity: float | None = None
    possible_similarity: float | None = None
    #: A confirmed-distinct pair leading by less than this goes to review. 0 turns it off.
    twin_review_margin: float = 0.10
