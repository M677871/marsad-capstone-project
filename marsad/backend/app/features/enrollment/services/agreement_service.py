"""Two-photo agreement applied to one face's match decision (docs/ML_PIPELINE.md, R-AGREE)."""

from __future__ import annotations

from collections.abc import Sequence

from mrsad_ml import MatchDecision, Thresholds, require_agreement, two_best_mean
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.enrollment.repositories import embedding_repository


async def guard_photo_agreement(
    session: AsyncSession,
    decision: MatchDecision,
    *,
    embedding: Sequence[float],
    model_version: str,
    thresholds: Thresholds,
    enabled: bool,
) -> MatchDecision:
    """Apply `mrsad_ml.require_agreement` when MATCH_TWO_PHOTO_AGREEMENT is on.

    Off, or for a reject, the decision is returned as it is and the database is not asked. On, the
    decided student's two most similar photos are read and their mean must clear the decision's
    thresholds too: a face that resembles one photo only becomes a review or nothing.
    """
    if not enabled or decision.outcome == "reject" or decision.student_id is None:
        return decision
    similarities = await embedding_repository.best_photo_similarities(
        session,
        student_id=decision.student_id,
        model_version=model_version,
        embedding=embedding,
    )
    agreement = two_best_mean(similarities) if similarities else None
    return require_agreement(decision, agreement, thresholds)
