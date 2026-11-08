"""Two-photo agreement: a face that resembles only one of a student's photos is not that student.

A student enrolls with three to five photos and is scored by the best of them (`max`). A stranger
who happens to look like ONE of those photos can clear MATCH_ACCEPT on that photo alone, and a
30-student roster offers 90 such chances per face, which is why unknown faces were auto-accepted
so often (docs/ML_PIPELINE.md, Part 2). A real student looks like all of their photos, so asking
that the two best agree costs almost nothing.

The rule never makes a decision less strict: an accept may become a review, a review may become
a reject, nothing moves the other way. It reuses the decision's own thresholds.
"""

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
    """Hold `decision` to its thresholds a second time, on its student's two-best-photo mean.

    `agreement` is `two_best_mean` of the decided student's photo similarities (None leaves the
    decision as it is). Below `thresholds.review` the face is rejected; below
    `thresholds.accept` an accept becomes a review. A reject is returned unchanged.
    """
    if decision.outcome == "reject" or agreement is None:
        return decision
    if agreement < thresholds.review:
        return MatchDecision("reject", None, decision.similarity, decision.runner_up)
    if decision.outcome == "accept" and agreement < thresholds.accept:
        return MatchDecision("review", decision.student_id, decision.similarity, decision.runner_up)
    return decision
