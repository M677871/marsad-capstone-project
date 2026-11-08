"""The auto-mark level: an accept below it is a question for the instructor, not a mark.

The rule never makes a decision less strict: an accept may become a review, nothing else moves.
It reads the decision's own score (the best enrollment photo, as the pgvector search returns it).
"""

from __future__ import annotations

from mrsad_ml.recognition.domain.match_decision import MatchDecision


def require_auto_mark_level(decision: MatchDecision, level: float | None) -> MatchDecision:
    """Hold an accept to `level`: below it, the same student and score become a review.

    `None` (the rule off), a review and a reject are returned unchanged. A score exactly at the
    level is kept, as `decide` keeps a score exactly at MATCH_ACCEPT.
    """
    if level is None or decision.outcome != "accept" or decision.similarity >= level:
        return decision
    return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)
