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
    """Apply the twin rule (`mrsad_ml.review_confirmed_twins`) to one face's decision."""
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
