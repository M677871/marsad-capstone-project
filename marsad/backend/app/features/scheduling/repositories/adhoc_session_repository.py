"""Every database access of extra sessions (spec §4.11 B)."""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, CourseSection
from app.core.reference.models.people import Instructor
from app.features.scheduling.models import AdhocAttendanceSession


async def visible_from(
    session: AsyncSession, principal: Principal, *, start: date, to_date: date | None
) -> Sequence[AdhocAttendanceSession]:
    """Extra sessions on sections the caller can see, from `start` (to `to_date` if given)."""
    statement = (
        select(AdhocAttendanceSession)
        .where(
            AdhocAttendanceSession.section_id.in_(
                select(visible_sections(principal).subquery().c.id)
            ),
            AdhocAttendanceSession.session_date >= start,
        )
        .order_by(AdhocAttendanceSession.session_date, AdhocAttendanceSession.start_time)
    )
    if to_date is not None:
        statement = statement.where(AdhocAttendanceSession.session_date <= to_date)
    return (await session.scalars(statement)).all()


async def section_course_instructor(
    session: AsyncSession, adhoc: AdhocAttendanceSession
) -> Row[tuple[CourseSection, Course, Instructor]]:
    """The section, its course and the session's instructor, for describing an extra session."""
    return (
        await session.execute(
            select(CourseSection, Course, Instructor)
            .join(Course, Course.id == CourseSection.course_id)
            .outerjoin(Instructor, Instructor.id == adhoc.instructor_id)
            .where(CourseSection.id == adhoc.section_id)
        )
    ).one()


async def get(session: AsyncSession, adhoc_id: uuid.UUID) -> AdhocAttendanceSession | None:
    return await session.get(AdhocAttendanceSession, adhoc_id)


async def get_section(session: AsyncSession, section_id: uuid.UUID) -> CourseSection | None:
    return await session.get(CourseSection, section_id)


def add(session: AsyncSession, adhoc: AdhocAttendanceSession) -> None:
    session.add(adhoc)


async def refresh(session: AsyncSession, adhoc: AdhocAttendanceSession) -> None:
    await session.refresh(adhoc)


async def delete(session: AsyncSession, adhoc: AdhocAttendanceSession) -> None:
    await session.delete(adhoc)


async def flush(session: AsyncSession) -> None:
    await session.flush()
