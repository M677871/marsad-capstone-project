import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.reference import Course, CourseSection, Instructor
from app.features.scheduling.dto import AdhocSessionCreate
from app.features.scheduling.models import AdhocAttendanceSession
from app.features.scheduling.repositories import adhoc_session_repository
from app.features.scheduling.services.schedule_service import local_date, tenant_timezone
from app.features.scheduling.validators import (
    found_adhoc,
    found_section,
    parse_hhmm,
    require_instructor,
    require_not_in_past,
    require_section_access,
)
from app.shared.errors import APIError
from app.shared.middleware.authenticate import Principal
from app.shared.middleware.authorize import can_access_section


async def create_adhoc_session(
    session: AsyncSession, principal: Principal, body: AdhocSessionCreate, *, now: datetime
) -> AdhocAttendanceSession:
    """Check, create and commit an extra session; the caller describes it."""
    require_section_access(await can_access_section(session, principal, body.section_id))

    today = local_date(now, tenant_timezone(principal))
    require_not_in_past(body.date, today)

    section = found_section(await adhoc_session_repository.get_section(session, body.section_id))

    instructor_id = require_instructor(
        principal.instructor.id if principal.instructor is not None else section.instructor_id
    )

    adhoc = AdhocAttendanceSession(
        id=uuid.uuid4(),
        section_id=body.section_id,
        instructor_id=instructor_id,
        session_date=body.date,
        start_time=parse_hhmm(body.start_time),
        end_time=parse_hhmm(body.end_time),
    )
    adhoc_session_repository.add(session, adhoc)
    await session.commit()
    await adhoc_session_repository.refresh(session, adhoc)
    return adhoc


async def delete_adhoc_session(
    session: AsyncSession, principal: Principal, adhoc_id: uuid.UUID
) -> None:
    found = await adhoc_session_repository.get(session, adhoc_id)
    allowed = found is not None and await can_access_section(session, principal, found.section_id)
    adhoc = found_adhoc(found, allowed)
    await adhoc_session_repository.delete(session, adhoc)
    try:
        await adhoc_session_repository.flush(session)
    except IntegrityError as error:
        await session.rollback()
        if not _attendance_refers_to_it(error):
            raise
        raise APIError(
            409,
            "attendance_taken",
            "Attendance has already been taken in this extra session, so it cannot be removed. "
            "Its attendance records are kept.",
        ) from None
    await session.commit()


async def visible_from(
    session: AsyncSession, principal: Principal, *, start: date, to_date: date | None
) -> Sequence[AdhocAttendanceSession]:
    """Extra sessions on sections the caller can see, from `start` (to `to_date` if given)."""
    return await adhoc_session_repository.visible_from(
        session, principal, start=start, to_date=to_date
    )


async def describe(
    session: AsyncSession, adhoc: AdhocAttendanceSession
) -> Row[tuple[CourseSection, Course, Instructor]]:
    """The section, its course and the session's instructor."""
    return await adhoc_session_repository.section_course_instructor(session, adhoc)


def _attendance_refers_to_it(error: IntegrityError) -> bool:
    driver = getattr(error.orig, "__cause__", None) or error.orig
    return (
        getattr(driver, "sqlstate", None) == "23503"
        and getattr(driver, "table_name", None) == "attendance_sessions"
    )
