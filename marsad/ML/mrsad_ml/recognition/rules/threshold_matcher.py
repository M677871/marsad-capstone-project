"""`decide` with its thresholds bound: the `Matcher` contract, for callers that hold a matcher."""

from __future__ import annotations

from collections.abc import Iterable

from mrsad_ml.recognition.domain.candidate import Candidate
from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.thresholds import Thresholds
from mrsad_ml.recognition.rules.match_rule import decide


class ThresholdMatcher:
    """`decide` with its thresholds bound, for callers that hold a matcher rather than settings.

    Implements `contracts.Matcher`.
    """

    def __init__(self, thresholds: Thresholds) -> None:
        self.thresholds = thresholds

    def decide(self, candidates: Iterable[Candidate]) -> MatchDecision:
        return decide(candidates, self.thresholds)
