"""Live attendance: start, watch, end, review, finalize (spec §4.4, plan §9.2, decision D3).

The shape of this API follows the one rule that governs the whole feature: **what the model saw
is a draft, and only Finalize turns it into a record with consequences.** So there is no
endpoint that writes an absence directly, and every human correction goes through
`manual_override_log`.

There is also no endpoint that takes a course id. A session can only be started from the key of
the session the system already detected (spec §4.11: no manual course picking).
"""

import uuid

from fastapi import APIRouter, BackgroundTasks, Request, status

from app.core.dependencies import (
    AppSettings,
    DBSession,
    Now,
    TeachingUser,
    get_channels,
    get_event_hub,
    get_sessionmaker,
)
from app.core.errors import APIError
from app.core.notifications import outbox as notifications
from app.features.absence_automation import state_machine as absence_automation
from app.features.attendance.dependencies import get_live_sessions
from app.features.attendance.dto import (
    AttendanceSessionResponse,
    FinalizeResponse,
    LiveSessionResponse,
    PendingSessionResponse,
    StartSessionRequest,
)
from app.features.attendance.routes.session_views import (
    describe_session,
    live_state_response,
    load_session,
    publish_drop_prompt,
)
from app.features.attendance.services import attendance_service
from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.attendance_service import (
    end_session,
    finalize_session,
    sessions_awaiting_finalization,
    start_session,
)
from app.features.scheduling import current_session, todays_sessions

router = APIRouter(prefix="/attendance", tags=["attendance"])


@router.post("/sessions", response_model=LiveSessionResponse, status_code=status.HTTP_201_CREATED)
async def start(
    body: StartSessionRequest,
    principal: TeachingUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
    now: Now,
) -> LiveSessionResponse:
    """Start taking attendance for the session happening now.

    Idempotent: starting an already-started session returns it rather than creating a second
    one, because a page reload must not split a class in two.
    """
    # The auto-detected session, plus anything else happening today that has not finished.
    # Detection picks ONE session (spec §4.11), but when two overlap the instructor must still
    # be able to start the other one — the page told them it exists.
    detected, _ = await current_session(session, principal, now=now)
    candidates = list(await todays_sessions(session, principal, now=now))
    if detected is not None and all(item.key != detected.key for item in candidates):
        candidates.append(detected)
    scheduled = next((item for item in candidates if item.key == body.session_key), None)
    if scheduled is None:
        raise APIError(
            404,
            "session_not_current",
            "That session is not the one happening now. Reload the page to see the current one.",
        )

    attendance, _created = await start_session(session, principal, scheduled=scheduled, now=now)
    await session.commit()
    return await live_state_response(session, principal, attendance, settings, request)


@router.get("/sessions/{session_id}", response_model=LiveSessionResponse)
async def live_state(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
) -> LiveSessionResponse:
    attendance = await load_session(session, principal, session_id)
    return await live_state_response(session, principal, attendance, settings, request)


@router.post("/sessions/{session_id}/end", response_model=AttendanceSessionResponse)
async def end(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> AttendanceSessionResponse:
    """Stop the cameras. Nothing is decided yet — absences appear only at Finalize."""
    attendance = await load_session(session, principal, session_id)
    await end_session(session, attendance, now=now)
    await session.commit()

    get_live_sessions(request).close(attendance.id)
    live_attendance.publish_session_state(
        get_event_hub(request),
        attendance,
        present=await attendance_service.present_count(session, attendance),
        now=now,
    )
    return await describe_session(session, attendance)


@router.get("/pending-finalization", response_model=list[PendingSessionResponse])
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


@router.post("/sessions/{session_id}/finalize", response_model=FinalizeResponse)
async def finalize(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    background: BackgroundTasks,
    now: Now,
) -> FinalizeResponse:
    """Write the absences and close the session (D3). This is where an absence starts to exist."""
    attendance = await load_session(session, principal, session_id)
    absences = await finalize_session(session, attendance, principal, now=now)

    # Spec §4.6 runs on every absence that becomes FINAL, which is exactly here — in the same
    # transaction, so an absence and the decision it triggers cannot disagree.
    outcomes = await absence_automation.run_for_session(session, attendance, now=now)

    # Only once it is committed: send the notices (after the response), and tell the instructor
    # about any new drop prompt. A mail server being down must never roll back an absence.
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
