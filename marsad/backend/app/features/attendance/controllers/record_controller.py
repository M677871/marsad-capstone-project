import uuid

from fastapi import Request

from app.features.attendance.controllers.session_views import live_state_response
from app.features.attendance.dependencies import get_live_sessions
from app.features.attendance.dto import (
    AttendanceRecordResponse,
    LiveSessionResponse,
    OverrideRequest,
    SuggestionDecision,
)
from app.features.attendance.enums.attendance_enums import AttendanceStatus
from app.features.attendance.services import attendance_service
from app.features.attendance.services.attendance_service import records_for
from app.shared.dependencies import AppSettings, DBSession, Now
from app.shared.middleware.authorize import TeachingUser


async def override(
    session_id: uuid.UUID,
    student_id: uuid.UUID,
    body: OverrideRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> AttendanceRecordResponse:
    """An instructor sets a student's attendance by hand."""
    attendance = await attendance_service.override_record(
        session,
        principal,
        session_id,
        student_id=student_id,
        status=body.status,
        reason=body.reason,
        now=now,
    )

    live = get_live_sessions(request).get(attendance.id)
    if live is not None:
        if body.status is AttendanceStatus.PRESENT:
            live.tracker.mark_externally(student_id)
        else:
            live.tracker.unmark_externally(student_id)
        live.resolve_suggestion(student_id)

    records = await records_for(session, attendance)
    updated = next(record for record in records if record.student_id == student_id)
    return AttendanceRecordResponse.from_record(updated)


async def decide_suggestion(
    session_id: uuid.UUID,
    student_id: uuid.UUID,
    body: SuggestionDecision,
    principal: TeachingUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
    now: Now,
) -> LiveSessionResponse:
    """Accept or dismiss a borderline match."""
    attendance = await attendance_service.confirm_suggestion(
        session,
        principal,
        session_id,
        student_id=student_id,
        confirm=body.decision == "confirm",
        now=now,
    )

    live = get_live_sessions(request).get(attendance.id)
    if live is not None:
        live.resolve_suggestion(student_id)
        if body.decision == "confirm":
            live.tracker.mark_externally(student_id)
        elif settings.suggestion_dismiss_for_session:
            live.dismissed.add(student_id)
    return await live_state_response(session, principal, attendance, settings, request)


async def confirm(
    session_id: uuid.UUID,
    student_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    now: Now,
) -> AttendanceRecordResponse:
    """The instructor agrees with what the model saw: `review_status` becomes `confirmed`."""
    attendance = await attendance_service.confirm_mark(
        session, principal, session_id, student_id=student_id, now=now
    )
    records = await records_for(session, attendance)
    return AttendanceRecordResponse.from_record(
        next(record for record in records if record.student_id == student_id)
    )
