"""Whether a report may cover a course or a semester (spec §4.7): 404, never 403.

The statements are in `repositories/scope_repository.py`; the rules every report follows are in
`report_service.py`.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, Semester
from app.features.reporting.repositories import scope_repository


async def course_in_scope(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    """A course the caller teaches (or directs). 404 rather than 403: whether a course exists in
    somebody else's university is not this caller's business to learn."""
    course = await scope_repository.course(session, course_id)
    if course is None or course.university_id != principal.university.id:
        raise APIError(404, "course_not_found", "No such course")
    visible = await scope_repository.course_visible(session, principal, course_id)
    if not visible:
        raise APIError(404, "course_not_found", "No such course")
    return course


async def semester_in_scope(
    session: AsyncSession, principal: Principal, semester_id: uuid.UUID
) -> Semester:
    semester = await scope_repository.semester(session, semester_id)
    if semester is None or semester.university_id != principal.university.id:
        raise APIError(404, "semester_not_found", "No such semester")
    return semester
