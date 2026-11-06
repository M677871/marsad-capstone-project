"""Extra attendance sessions an instructor adds outside the SIS timetable (spec §4.11 B).

Operational scheduling only: an extra session stays in Mrsad and is never written back to the SIS.
"""

import uuid
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.identity.services.access import can_access_section
from app.core.identity.services.principal import Principal
from app.features.scheduling.dto import AdhocSessionCreate
from app.features.scheduling.models import AdhocAttendanceSession
from app.features.scheduling.repositories import adhoc_session_repository
from app.features.scheduling.services.schedule_service import local_date, tenant_timezone
from app.features.scheduling.validators import parse_hhmm


async def create_adhoc_session(
    session: AsyncSession, principal: Principal, body: AdhocSessionCreate, *, now: datetime
) -> AdhocAttendanceSession:
    """Check, create and commit an extra session; the caller describes it."""
    if not await can_access_section(session, principal, body.section_id):
        raise APIError(404, "not_found", "Section not found")

    today = local_date(now, tenant_timezone(principal))
    if body.date < today:
        raise APIError(422, "date_in_past", "An extra session cannot be created in the past")

    section = await adhoc_session_repository.get_section(session, body.section_id)
    if section is None:
        raise APIError(404, "not_found", "Section not found")

    instructor_id = (
        principal.instructor.id if principal.instructor is not None else section.instructor_id
    )
    if instructor_id is None:
        raise APIError(
            422,
            "section_has_no_instructor",
            "Assign an instructor to this section in the SIS before adding an extra session",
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
    adhoc = await adhoc_session_repository.get(session, adhoc_id)
    if adhoc is None or not await can_access_section(session, principal, adhoc.section_id):
        raise APIError(404, "not_found", "Extra session not found")
    await adhoc_session_repository.delete(session, adhoc)
    try:
        await adhoc_session_repository.flush(session)
    except IntegrityError as error:
        await session.rollback()
        if not _attendance_refers_to_it(error):
            raise
        # The attendance taken in it (and any absences it finalized) must outlive the timetable
        # entry, so the database refuses the delete; say so instead of failing with a 500.
        raise APIError(
            409,
            "attendance_taken",
            "Attendance has already been taken in this extra session, so it cannot be removed. "
            "Its attendance records are kept.",
        ) from None
    await session.commit()


def _attendance_refers_to_it(error: IntegrityError) -> bool:
    """True when the refusal is attendance_sessions' foreign key to this extra session."""
    # Under the asyncpg dialect the driver's own error, which names the table, is the cause.
    driver = getattr(error.orig, "__cause__", None) or error.orig
    return (
        getattr(driver, "sqlstate", None) == "23503"  # foreign_key_violation
        and getattr(driver, "table_name", None) == "attendance_sessions"
    )
