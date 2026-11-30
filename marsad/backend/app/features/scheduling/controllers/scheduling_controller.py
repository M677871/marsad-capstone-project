import uuid
from datetime import date
from typing import Annotated

from fastapi import Query

from app.core.dependencies import DBSession, Now, TeachingUser, UniversityUser
from app.core.enums import Role
from app.core.identity.services.principal import Principal
from app.features.attendance import attendance_service
from app.features.scheduling.dto import (
    AdhocSessionCreate,
    AdhocSessionResponse,
    CurrentSessionResponse,
    DashboardResponse,
    MeetingAttendanceResponse,
    ScheduledSessionResponse,
)
from app.features.scheduling.models import AdhocAttendanceSession
from app.features.scheduling.repositories import adhoc_session_repository
from app.features.scheduling.services import (
    ScheduledSession,
    adhoc_session_service,
    current_session,
    local_date,
    tenant_timezone,
    todays_sessions,
)


async def _meeting_attendance(
    session: DBSession, principal: Principal, meetings: list[ScheduledSession]
) -> dict[str, MeetingAttendanceResponse]:
    """How far each meeting's attendance has gone, for the people who take it."""
    if principal.role not in (Role.INSTRUCTOR, Role.DIRECTOR):
        return {}
    found = await attendance_service.meeting_attendance(
        session, university_id=principal.university.id, meetings=meetings
    )
    return {
        key: MeetingAttendanceResponse(session_id=item.session_id, status=item.status)
        for key, item in found.items()
    }


async def get_today(principal: UniversityUser, session: DBSession, now: Now) -> DashboardResponse:
    sessions = await todays_sessions(session, principal, now=now)
    attendance = await _meeting_attendance(session, principal, sessions)
    return DashboardResponse(
        date=local_date(now, tenant_timezone(principal)),
        timezone=principal.university.timezone,
        now=now,
        sessions=[
            ScheduledSessionResponse.from_session(s, now=now, attendance=attendance.get(s.key))
            for s in sessions
        ],
    )


async def get_current_session(
    principal: TeachingUser, session: DBSession, now: Now
) -> CurrentSessionResponse:
    """The one session happening right now, or nothing."""
    detected, others = await current_session(session, principal, now=now)
    attendance = await _meeting_attendance(session, principal, [detected] if detected else [])
    return CurrentSessionResponse(
        now=now,
        timezone=principal.university.timezone,
        session=(
            ScheduledSessionResponse.from_session(
                detected, now=now, attendance=attendance.get(detected.key)
            )
            if detected
            else None
        ),
        other_matches=others,
    )


async def _adhoc_response(
    session: DBSession, adhoc: AdhocAttendanceSession
) -> AdhocSessionResponse:
    section, course, instructor = await adhoc_session_repository.section_course_instructor(
        session, adhoc
    )
    return AdhocSessionResponse.from_rows(adhoc, section, course, instructor)


async def list_adhoc_sessions(
    principal: UniversityUser,
    session: DBSession,
    now: Now,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
) -> list[AdhocSessionResponse]:
    """Ad-hoc sessions the caller can see; defaults to today onwards."""
    today = local_date(now, tenant_timezone(principal))
    start = from_date or today
    rows = await adhoc_session_repository.visible_from(
        session, principal, start=start, to_date=to_date
    )
    return [await _adhoc_response(session, row) for row in rows]


async def create_adhoc_session(
    body: AdhocSessionCreate, principal: TeachingUser, session: DBSession, now: Now
) -> AdhocSessionResponse:
    """An EXTRA attendance session outside the regular SIS schedule (spec §4.11 B)."""
    adhoc = await adhoc_session_service.create_adhoc_session(session, principal, body, now=now)
    return await _adhoc_response(session, adhoc)


async def delete_adhoc_session(
    adhoc_id: uuid.UUID, principal: TeachingUser, session: DBSession
) -> None:
    await adhoc_session_service.delete_adhoc_session(session, principal, adhoc_id)
