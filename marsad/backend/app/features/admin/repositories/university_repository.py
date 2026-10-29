"""The universities (tenants) the Platform Admin manages."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.reference.models.tenant import University


async def all_in_onboarding_order(session: AsyncSession) -> Sequence[University]:
    return (await session.scalars(select(University).order_by(University.created_at))).all()


async def get(session: AsyncSession, university_id: uuid.UUID) -> University | None:
    return await session.get(University, university_id)


async def by_sis_id(session: AsyncSession, sis_university_id: str) -> University | None:
    university: University | None = await session.scalar(
        select(University).where(University.sis_university_id == sis_university_id)
    )
    return university


def add(session: AsyncSession, university: University) -> None:
    session.add(university)


async def refresh(session: AsyncSession, university: University) -> None:
    await session.refresh(university)
