"""Dashboard, attendance auto-detection, and ad-hoc extra sessions (spec §4.11)."""

import uuid
from datetime import date, time
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select

from app.core.deps import DBSession, Now, TeachingUser, UniversityUser
from app.core.errors import APIError
from app.core.identity.access import can_access_section, visible_sections
from app.core.reference.academic import Course, CourseSection
from app.core.reference.people import Instructor
from app.core.schemas import InstructorSummary, SessionCourse, SessionSectionResponse
from app.features.scheduling.models import AdhocAttendanceSession
from app.features.scheduling.schemas import (
    AdhocSessionCreate,
    AdhocSessionResponse,
    CurrentSessionResponse,
    DashboardResponse,
    ScheduledSessionResponse,
)
from app.features.scheduling.service import (
    current_session,
    local_date,
    tenant_timezone,
    todays_sessions,
)

router = APIRouter(tags=["scheduling"])


def _parse_time(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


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
    row = (
        await session.execute(
            select(CourseSection, Course, Instructor)
            .join(Course, Course.id == CourseSection.course_id)
            .outerjoin(Instructor, Instructor.id == adhoc.instructor_id)
            .where(CourseSection.id == adhoc.section_id)
        )
    ).one()
    section, course, instructor = row
    return AdhocSessionResponse(
        id=adhoc.id,
        course=SessionCourse.model_validate(course),
        section=SessionSectionResponse(
            id=section.id, section_name=section.section_name, room=section.room
        ),
        instructor=InstructorSummary.model_validate(instructor) if instructor else None,
        date=adhoc.session_date,
        start_time=adhoc.start_time.strftime("%H:%M"),
        end_time=adhoc.end_time.strftime("%H:%M"),
        created_at=adhoc.created_at,
    )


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
    rows = (await session.scalars(statement)).all()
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
    if not await can_access_section(session, principal, body.section_id):
        raise APIError(404, "not_found", "Section not found")

    today = local_date(now, tenant_timezone(principal))
    if body.date < today:
        raise APIError(422, "date_in_past", "An extra session cannot be created in the past")

    section = await session.get(CourseSection, body.section_id)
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
        start_time=_parse_time(body.start_time),
        end_time=_parse_time(body.end_time),
    )
    session.add(adhoc)
    await session.commit()
    await session.refresh(adhoc)
    return await _adhoc_response(session, adhoc)


@router.delete("/adhoc-sessions/{adhoc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_adhoc_session(
    adhoc_id: uuid.UUID, principal: TeachingUser, session: DBSession
) -> None:
    adhoc = await session.get(AdhocAttendanceSession, adhoc_id)
    if adhoc is None or not await can_access_section(session, principal, adhoc.section_id):
        raise APIError(404, "not_found", "Extra session not found")
    await session.delete(adhoc)
    await session.commit()
