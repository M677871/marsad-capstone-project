from __future__ import annotations

from mrsad_ml.recognition.domain.match_decision import MatchDecision


def review_confirmed_twins(
    decision: MatchDecision, *, confirmed_distinct: bool, margin: float
) -> MatchDecision:
    """A confirmed-distinct pair (twins) too close to tell apart goes to a human."""
    if (
        decision.outcome != "accept"
        or not confirmed_distinct
        or decision.runner_up is None
        or decision.similarity - decision.runner_up >= margin
    ):
        return decision
    return MatchDecision(
        "review", decision.student_id, decision.similarity, decision.runner_up, ambiguous=True
    )
