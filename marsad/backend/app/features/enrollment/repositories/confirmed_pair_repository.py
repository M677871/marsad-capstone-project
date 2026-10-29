"""Confirmed-distinct pairs (twins): students a director confirmed are different people."""

from __future__ import annotations

import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.enrollment.models import ConfirmedDistinctPair


def canonical_pair(first: uuid.UUID, second: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    """The order a pair is stored in (`student_a_id < student_b_id`, as Postgres orders UUIDs)."""
    return (first, second) if first < second else (second, first)


async def confirmed_distinct_from(session: AsyncSession, student_id: uuid.UUID) -> set[uuid.UUID]:
    """Every student a director confirmed is a different person from this one."""
    rows = await session.execute(
        select(ConfirmedDistinctPair.student_a_id, ConfirmedDistinctPair.student_b_id).where(
            or_(
                ConfirmedDistinctPair.student_a_id == student_id,
                ConfirmedDistinctPair.student_b_id == student_id,
            )
        )
    )
    return {a if b == student_id else b for a, b in rows.all()}


async def are_confirmed_distinct(
    session: AsyncSession, first: uuid.UUID, second: uuid.UUID
) -> bool:
    a, b = canonical_pair(first, second)
    found = await session.scalar(
        select(ConfirmedDistinctPair.id).where(
            and_(ConfirmedDistinctPair.student_a_id == a, ConfirmedDistinctPair.student_b_id == b)
        )
    )
    return found is not None
