from __future__ import annotations

from collections.abc import Sequence

from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.thresholds import Thresholds


def two_best_mean(similarities: Sequence[float]) -> float:
    """The mean of the two highest similarities; with one photo, that photo's similarity."""
    if not similarities:
        raise ValueError("a student has at least one photo")
    best = sorted(similarities, reverse=True)[:2]
    return sum(best) / len(best)


def require_agreement(
    decision: MatchDecision, agreement: float | None, thresholds: Thresholds
) -> MatchDecision:
    """Hold `decision` to its thresholds a second time, on its student's two-best-photo mean."""
    if decision.outcome == "reject" or agreement is None:
        return decision
    if agreement < thresholds.review:
        return MatchDecision("reject", None, decision.similarity, decision.runner_up)
    if decision.outcome == "accept" and agreement < thresholds.accept:
        return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)
    return decision
