"""The twin rule applied to one face's match decision (ARCHITECTURE.md §5.9)."""

from __future__ import annotations

from collections.abc import Sequence

from mrsad_ml import Candidate, MatchDecision, review_confirmed_twins
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.enrollment.repositories import confirmed_pair_repository


async def guard_confirmed_twins(
    session: AsyncSession,
    decision: MatchDecision,
    candidates: Sequence[Candidate],
    *,
    margin: float,
) -> tuple[MatchDecision, Candidate | None]:
    """Apply the twin rule (`mrsad_ml.review_confirmed_twins`) to one face's decision.

    Returns the decision, turned into a review when the best two candidates are a confirmed
    pair leading by less than `margin` (TWIN_REVIEW_MARGIN), and the other twin when it did, so
    the instructor is shown both. The database is only asked when the rule could apply: an
    accept whose runner-up is within the margin.
    """
    if (
        margin <= 0
        or decision.outcome != "accept"
        or len(candidates) < 2
        or decision.runner_up is None
        or decision.similarity - decision.runner_up >= margin
    ):
        return decision, None
    best, other = candidates[0], candidates[1]
    distinct = await confirmed_pair_repository.are_confirmed_distinct(
        session, best.student_id, other.student_id
    )
    guarded = review_confirmed_twins(decision, confirmed_distinct=distinct, margin=margin)
    return guarded, (other if guarded is not decision else None)
