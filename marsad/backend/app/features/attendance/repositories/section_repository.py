from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.reference import Course, CourseSection


async def course(session: AsyncSession, course_id: uuid.UUID) -> Course | None:
    return await session.get(Course, course_id)


async def by_ids(session: AsyncSession, section_ids: list[uuid.UUID]) -> Sequence[CourseSection]:
    return (
        await session.scalars(select(CourseSection).where(CourseSection.id.in_(section_ids)))
    ).all()
