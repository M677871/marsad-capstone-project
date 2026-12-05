import uuid

from fastapi import BackgroundTasks, Request

from app.features.absence_automation import state_machine as absence_automation
from app.features.attendance.controllers.session_views import (
    describe_session,
    live_state_response,
    publish_drop_prompt,
)
from app.features.attendance.dependencies import get_live_sessions
from app.features.attendance.dto import (
    AttendanceSessionResponse,
    FinalizeResponse,
    LiveSessionResponse,
    PendingSessionResponse,
    StartSessionRequest,
)
from app.features.attendance.services import attendance_service
from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.attendance_service import (
    finalize_session,
    sessions_awaiting_finalization,
)
from app.features.notifications import get_channels
from app.features.notifications import outbox as notifications
from app.shared.dependencies import AppSettings, DBSession, Now, get_event_hub, get_sessionmaker
from app.shared.middleware.authorize import TeachingUser


async def start(
    body: StartSessionRequest,
    principal: TeachingUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
    now: Now,
) -> LiveSessionResponse:
    """Start taking attendance for the session happening now."""
    attendance = await attendance_service.start_current(
        session, principal, session_key=body.session_key, now=now
    )
    return await live_state_response(session, principal, attendance, settings, request)


async def live_state(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
) -> LiveSessionResponse:
    attendance = await attendance_service.require_session(session, principal, session_id)
    return await live_state_response(session, principal, attendance, settings, request)


async def end(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> AttendanceSessionResponse:
    """Stop the cameras."""
    attendance = await attendance_service.end_managed(session, principal, session_id, now=now)

    get_live_sessions(request).close(attendance.id)
    live_attendance.publish_session_state(
        get_event_hub(request),
        attendance,
        present=await attendance_service.present_count(session, attendance),
        now=now,
    )
    return await describe_session(session, attendance)


async def pending(principal: TeachingUser, session: DBSession) -> list[PendingSessionResponse]:
    """Ended sessions still waiting to be finalized (they leave the dashboard when they end)."""
    out = []
    for attendance in await sessions_awaiting_finalization(session, principal):
        described = await describe_session(session, attendance)
        out.append(
            PendingSessionResponse(
                id=described.id,
                course=described.course,
                sections=described.sections,
                session_date=described.session_date,
                start_time=described.start_time,
                end_time=described.end_time,
                ended_at=described.ended_at,
                present_count=described.present_count,
                roster_count=described.roster_count,
            )
        )
    return out


async def finalize(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    background: BackgroundTasks,
    now: Now,
) -> FinalizeResponse:
    """Write the absences and close the session (D3)."""
    attendance = await attendance_service.require_session(session, principal, session_id)
    absences = await finalize_session(session, attendance, principal, now=now)

    outcomes = await absence_automation.run_for_session(session, attendance, now=now)

    await notifications.commit_and_deliver(
        session,
        [item for outcome in outcomes for item in outcome.queued],
        sessionmaker=get_sessionmaker(request),
        channels=get_channels(request),
        background=background,
    )
    for outcome in outcomes:
        if outcome.prompt_created is not None:
            publish_drop_prompt(request, principal, outcome, attendance)

    get_live_sessions(request).close(attendance.id)
    present = await attendance_service.present_count(session, attendance)
    live_attendance.publish_session_state(
        get_event_hub(request), attendance, present=present, now=now
    )
    assert attendance.finalized_at is not None  # noqa: S101 - set by finalize_session
    return FinalizeResponse(
        session_id=attendance.id,
        present=present,
        absent=len(absences),
        finalized_at=attendance.finalized_at,
    )
