"""Dashboard, attendance auto-detection, and ad-hoc extra sessions (spec §4.11)."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.dependencies import DBSession, Now, TeachingUser, UniversityUser
from app.features.scheduling.dto import (
    AdhocSessionCreate,
    AdhocSessionResponse,
    CurrentSessionResponse,
    DashboardResponse,
    ScheduledSessionResponse,
)
from app.features.scheduling.models import AdhocAttendanceSession
from app.features.scheduling.repositories import adhoc_session_repository
from app.features.scheduling.services import (
    adhoc_session_service,
    current_session,
    local_date,
    tenant_timezone,
    todays_sessions,
)

router = APIRouter(tags=["scheduling"])


@router.get("/dashboard/today", response_model=DashboardResponse)
async def get_today(principal: UniversityUser, session: DBSession, now: Now) -> DashboardResponse:
    sessions = await todays_sessions(session, principal, now=now)
    return DashboardResponse(
        date=local_date(now, tenant_timezone(principal)),
        timezone=principal.university.timezone,
        now=now,
        sessions=[ScheduledSessionResponse.from_session(s, now=now) for s in sessions],
    )


@router.get("/attendance/current", response_model=CurrentSessionResponse)
async def get_current_session(
    principal: TeachingUser, session: DBSession, now: Now
) -> CurrentSessionResponse:
    """The one session happening right now, or nothing. There is deliberately no course picker."""
    detected, others = await current_session(session, principal, now=now)
    return CurrentSessionResponse(
        now=now,
        timezone=principal.university.timezone,
        session=ScheduledSessionResponse.from_session(detected, now=now) if detected else None,
        other_matches=others,
    )


async def _adhoc_response(
    session: DBSession, adhoc: AdhocAttendanceSession
) -> AdhocSessionResponse:
    section, course, instructor = await adhoc_session_repository.section_course_instructor(
        session, adhoc
    )
    return AdhocSessionResponse.from_rows(adhoc, section, course, instructor)


@router.get("/adhoc-sessions", response_model=list[AdhocSessionResponse])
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


@router.post(
    "/adhoc-sessions", response_model=AdhocSessionResponse, status_code=status.HTTP_201_CREATED
)
async def create_adhoc_session(
    body: AdhocSessionCreate, principal: TeachingUser, session: DBSession, now: Now
) -> AdhocSessionResponse:
    """An EXTRA attendance session outside the regular SIS schedule (spec §4.11 B).

    Operational scheduling only: it stays in Mrsad and is never written back to the SIS.
    """
    adhoc = await adhoc_session_service.create_adhoc_session(session, principal, body, now=now)
    return await _adhoc_response(session, adhoc)


@router.delete("/adhoc-sessions/{adhoc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_adhoc_session(
    adhoc_id: uuid.UUID, principal: TeachingUser, session: DBSession
) -> None:
    await adhoc_session_service.delete_adhoc_session(session, principal, adhoc_id)
