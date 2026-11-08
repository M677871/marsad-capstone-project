"""The accept / review / reject thresholds, and how a student's several photos become one score."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

#: How a student's enrollment vectors become one score (rules/student_scoring.py).
Combine = Literal["max", "mean", "centroid"]


@dataclass(frozen=True)
class MatchingConfig:
    """Similarity to accept / review / reject (rules/match_rule.py), and how a student's several
    enrollment photos become one score (rules/student_scoring.py). The backend's MATCH_* settings
    carry the same defaults (a test pins them together); the measurements behind them are in
    docs/ML_PIPELINE.md, R-THRESH and R-COMBINE."""

    #: At or above, and clear of the runner-up by `margin`: marked automatically (K-of-T).
    accept: float = 0.47
    #: At or above: offered to the instructor as a suggestion, never marked on its own.
    review: float = 0.39
    margin: float = 0.05
    combine: Combine = "max"


#: How many of a face's nearest students the decision reads: the best, and the runner-up it must
#: lead by the margin (`decide`). A search for one face asks for exactly this many.
DECISION_CANDIDATES = 2
