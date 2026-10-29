"""The sections a caller can see, with what GET /api/sections shows of each."""

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import CourseSection


async def visible_with_details(
    session: AsyncSession, principal: Principal, *, semester_id: uuid.UUID | None
) -> Sequence[CourseSection]:
    """All (director), assigned (instructor) or enrolled (student), with course, semester and
    instructor loaded."""
    statement = visible_sections(principal).options(
        selectinload(CourseSection.course),
        selectinload(CourseSection.semester),
        selectinload(CourseSection.instructor),
    )
    if semester_id is not None:
        statement = statement.where(CourseSection.semester_id == semester_id)
    return (await session.scalars(statement)).all()
