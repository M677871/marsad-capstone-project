"""What the attendance routes share: finding a session the caller may manage, describing it,
its live view, and announcing a drop prompt."""

import uuid

from fastapi import Request

from app.core.dependencies import AppSettings, DBSession, get_event_hub
from app.core.dto import SessionCourse, SessionSectionResponse
from app.core.enums import AttendanceSessionStatus
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.absence_automation import drop_decision_service as drop_decisions
from app.features.absence_automation import state_machine as absence_automation
from app.features.attendance.dependencies import get_live_sessions
from app.features.attendance.dto import (
    AttendanceRecordResponse,
    AttendanceSessionResponse,
    LiveSessionResponse,
    RosterStudentResponse,
    SuggestionResponse,
    TwinCandidateResponse,
)
from app.features.attendance.models import AttendanceSession
from app.features.attendance.repositories import section_repository, session_repository
from app.features.attendance.services import attendance_service
from app.features.attendance.services.attendance_service import (
    can_manage,
    records_for,
    session_roster,
)


def publish_drop_prompt(
    request: Request,
    principal: Principal,
    outcome: absence_automation.AutomationOutcome,
    attendance: AttendanceSession,
) -> None:
    """Spec §4.6: the drop prompt is an in-platform decision — a live alert plus a dashboard
    item, never an email."""
    prompt = outcome.prompt_created
    assert prompt is not None  # noqa: S101 - guarded by the caller
    drop_decisions.publish_prompt(
        get_event_hub(request), prompt, university_id=principal.university.id
    )


async def load_session(
    session: DBSession, principal: Principal, session_id: uuid.UUID
) -> AttendanceSession:
    attendance = await session_repository.get(session, session_id)
    if attendance is None or not await can_manage(session, principal, attendance):
        # A session belonging to someone else is not this caller's business to distinguish from
        # one that does not exist.
        raise APIError(404, "session_not_found", "No such attendance session")
    return attendance


async def describe_session(
    session: DBSession, attendance: AttendanceSession
) -> AttendanceSessionResponse:
    course = await section_repository.course(session, attendance.course_id)
    sections = await section_repository.by_ids(session, attendance.section_ids)
    roster = await session_roster(session, attendance)
    return AttendanceSessionResponse(
        id=attendance.id,
        status=attendance.status,
        source=attendance.source,
        course=SessionCourse(
            id=attendance.course_id,
            course_code=course.course_code if course else "",
            course_name=course.course_name if course else "",
        ),
        sections=[SessionSectionResponse.model_validate(s) for s in sections],
        session_date=attendance.session_date.isoformat(),
        start_time=attendance.start_time,
        end_time=attendance.end_time,
        ended_at=attendance.ended_at,
        finalized_at=attendance.finalized_at,
        present_count=await attendance_service.present_count(session, attendance),
        roster_count=len(roster),
        accepting_frames=attendance.status is AttendanceSessionStatus.ACTIVE,
    )


async def live_state_response(
    session: DBSession,
    principal: Principal,
    attendance: AttendanceSession,
    settings: AppSettings,
    request: Request,
) -> LiveSessionResponse:
    roster = await session_roster(session, attendance)
    records = await records_for(session, attendance)
    recorded = {record.student_id for record in records}

    live = get_live_sessions(request).get(attendance.id)
    if live is not None:
        # Keep the in-memory roster in step with the database: a student who dropped since the
        # session started must stop being markable.
        live.sections_by_student = {entry.student_id: entry.section_id for entry in roster}
        live.names = {entry.student_id: entry.name for entry in roster}

    suggestions = [
        SuggestionResponse(
            student_id=s.student_id,
            name=s.name,
            similarity=s.similarity,
            sightings=s.sightings,
            first_seen=s.first_seen,
            last_seen=s.last_seen,
            twin=(
                TwinCandidateResponse(
                    student_id=s.twin.student_id, name=s.twin.name, similarity=s.twin.similarity
                )
                if s.twin
                else None
            ),
        )
        for s in (live.suggestions.values() if live else [])
        if s.student_id not in recorded
    ]

    return LiveSessionResponse(
        session=await describe_session(session, attendance),
        roster=[RosterStudentResponse.from_entry(entry) for entry in roster],
        records=[AttendanceRecordResponse.from_record(record) for record in records],
        suggestions=suggestions,
        not_yet_seen=[
            RosterStudentResponse.from_entry(entry)
            for entry in roster
            if entry.student_id not in recorded
        ],
        cameras=live.cameras if live else 0,
        frames_processed=live.frames_processed if live else 0,
    )
