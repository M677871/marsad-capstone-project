from __future__ import annotations

from collections.abc import Iterable

from mrsad_ml.recognition.domain.candidate import Candidate
from mrsad_ml.recognition.domain.match_decision import MatchDecision
from mrsad_ml.recognition.domain.thresholds import Thresholds


def decide(candidates: Iterable[Candidate], thresholds: Thresholds) -> MatchDecision:
    """Pick the identity for one detected face."""
    ranked = sorted(candidates, key=lambda candidate: candidate.similarity, reverse=True)
    if not ranked:
        return MatchDecision("reject", None, similarity=0.0, runner_up=None)

    best = ranked[0]
    runner_up = ranked[1].similarity if len(ranked) > 1 else None
    clear = runner_up is None or (best.similarity - runner_up) >= thresholds.margin

    if best.similarity >= thresholds.accept and clear:
        return MatchDecision("accept", best.student_id, best.similarity, runner_up)
    if best.similarity >= thresholds.review:
        return MatchDecision(
            "review", best.student_id, best.similarity, runner_up, ambiguous=not clear
        )
    return MatchDecision("reject", None, best.similarity, runner_up)
