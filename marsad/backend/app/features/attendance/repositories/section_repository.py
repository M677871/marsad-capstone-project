"""The course and sections an attendance session covers, and the sections a caller may see."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, CourseSection


async def course(session: AsyncSession, course_id: uuid.UUID) -> Course | None:
    return await session.get(Course, course_id)


async def by_ids(session: AsyncSession, section_ids: list[uuid.UUID]) -> Sequence[CourseSection]:
    return (
        await session.scalars(select(CourseSection).where(CourseSection.id.in_(section_ids)))
    ).all()


async def visible_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    rows = await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
    return set(rows.all())
