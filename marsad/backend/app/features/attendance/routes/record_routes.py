"""An instructor's corrections to a session's records: override, borderline matches, confirm."""

import uuid

from fastapi import APIRouter, Request

from app.core.dependencies import AppSettings, DBSession, Now, TeachingUser
from app.core.enums import AttendanceSessionStatus, AttendanceStatus
from app.core.errors import APIError
from app.features.attendance.dependencies import get_live_sessions
from app.features.attendance.dto import (
    AttendanceRecordResponse,
    LiveSessionResponse,
    OverrideRequest,
    SuggestionDecision,
)
from app.features.attendance.routes.session_views import live_state_response, load_session
from app.features.attendance.services.attendance_service import (
    confirm_ai_mark,
    records_for,
    set_record,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])


@router.patch(
    "/sessions/{session_id}/records/{student_id}", response_model=AttendanceRecordResponse
)
async def override(
    session_id: uuid.UUID,
    student_id: uuid.UUID,
    body: OverrideRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> AttendanceRecordResponse:
    """An instructor sets a student's attendance by hand. Always logged (spec §4.7)."""
    attendance = await load_session(session, principal, session_id)
    if attendance.status is AttendanceSessionStatus.FINALIZED:
        raise APIError(
            409,
            "already_finalized",
            "This session has been finalized, so its records can no longer be changed",
        )
    await set_record(
        session,
        attendance,
        principal,
        student_id=student_id,
        status=body.status,
        reason=body.reason,
        now=now,
    )
    await session.commit()

    # Keep the camera in step: a student the instructor marked absent must be countable again,
    # and one marked present must stop being counted.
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


@router.post("/sessions/{session_id}/suggestions/{student_id}", response_model=LiveSessionResponse)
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
    """Accept or dismiss a borderline match. Accepting marks the student as a human decision."""
    attendance = await load_session(session, principal, session_id)

    if body.decision == "confirm":
        await set_record(
            session,
            attendance,
            principal,
            student_id=student_id,
            status=AttendanceStatus.PRESENT,
            reason="confirmed a borderline match",
            now=now,
        )
        await session.commit()

    live = get_live_sessions(request).get(attendance.id)
    if live is not None:
        live.resolve_suggestion(student_id)
        if body.decision == "confirm":
            live.tracker.mark_externally(student_id)
        elif settings.suggestion_dismiss_for_session:
            live.dismissed.add(student_id)
    return await live_state_response(session, principal, attendance, settings, request)


@router.post(
    "/sessions/{session_id}/records/{student_id}/confirm",
    response_model=AttendanceRecordResponse,
)
async def confirm(
    session_id: uuid.UUID,
    student_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    now: Now,
) -> AttendanceRecordResponse:
    """The instructor agrees with what the model saw: `review_status` becomes `confirmed`.

    The mark stays attributed to the AI — a human agreeing is not a human observation.
    """
    attendance = await load_session(session, principal, session_id)
    await confirm_ai_mark(session, attendance, principal, student_id=student_id, now=now)
    await session.commit()
    records = await records_for(session, attendance)
    return AttendanceRecordResponse.from_record(
        next(record for record in records if record.student_id == student_id)
    )
