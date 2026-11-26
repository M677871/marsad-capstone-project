from __future__ import annotations

from mrsad_ml.recognition.domain.match_decision import MatchDecision


def require_auto_mark_level(decision: MatchDecision, level: float | None) -> MatchDecision:
    """Hold an accept to `level`: below it, the same student and score become a review."""
    if level is None or decision.outcome != "accept" or decision.similarity >= level:
        return decision
    return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)
