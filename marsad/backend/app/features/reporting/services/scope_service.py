from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.reference import Course, Semester
from app.features.reporting.repositories import scope_repository
from app.features.reporting.validators import (
    course_in_university,
    require_course_visible,
    semester_in_university,
)
from app.shared.middleware.authenticate import Principal


async def course_in_scope(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    """A course the caller teaches (or directs)."""
    course = course_in_university(
        await scope_repository.course(session, course_id), principal.university.id
    )
    require_course_visible(await scope_repository.course_visible(session, principal, course_id))
    return course


async def semester_in_scope(
    session: AsyncSession, principal: Principal, semester_id: uuid.UUID
) -> Semester:
    return semester_in_university(
        await scope_repository.semester(session, semester_id), principal.university.id
    )
