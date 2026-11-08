"""The twin rule: a confirmed-distinct pair too close to tell apart goes to a human.

ARCHITECTURE.md §5.9 has the measurements behind it.
"""

from __future__ import annotations

from mrsad_ml.recognition.domain.match_decision import MatchDecision


def review_confirmed_twins(
    decision: MatchDecision, *, confirmed_distinct: bool, margin: float
) -> MatchDecision:
    """A confirmed-distinct pair (twins) too close to tell apart goes to a human.

    `confirmed_distinct` says the top two candidates are two students a director confirmed are
    different people although their faces are close. When they are, an accept that leads its
    runner-up by less than `margin` becomes a review: the instructor decides, because the stock
    model cannot reliably separate identical twins. Anything else is returned unchanged, and
    `margin=0` turns the rule off.
    """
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
