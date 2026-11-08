"""The matcher's role: a face's scored roster (best photo per student) to accept, review or reject.

Implemented by `ThresholdMatcher` (rules/threshold_matcher.py).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from mrsad_ml.recognition.domain.candidate import Candidate
    from mrsad_ml.recognition.domain.match_decision import MatchDecision


class Matcher(Protocol):
    """A face's scored roster (best photo per student) to accept, review or reject."""

    def decide(self, candidates: Iterable[Candidate]) -> MatchDecision: ...
