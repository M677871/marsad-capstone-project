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
from sqlalchemy import select

from app.core.deps import AppSettings, DBSession, Now, TeachingUser
from app.core.enums import AttendanceSessionStatus, AttendanceStatus
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.notifications import outbox as notifications
from app.core.notifications.channels import Channels
from app.core.realtime.hub import EventHub
from app.core.reference.academic import Course, CourseSection
from app.core.schemas import SessionCourse, SessionSectionResponse
from app.features.absence_automation import decisions as drop_decisions
from app.features.absence_automation import state_machine as absence_automation
from app.features.attendance import live as live_attendance
from app.features.attendance import service as attendance_service
from app.features.attendance.live_state import LiveSessionRegistry
from app.features.attendance.models import AttendanceSession
from app.features.attendance.schemas import (
    AttendanceRecordResponse,
    AttendanceSessionResponse,
    FinalizeResponse,
    LiveSessionResponse,
    OverrideRequest,
    PendingSessionResponse,
    RosterStudentResponse,
    StartSessionRequest,
    SuggestionDecision,
    SuggestionResponse,
    TwinCandidateResponse,
)
from app.features.attendance.service import (
    can_manage,
    confirm_ai_mark,
    end_session,
    finalize_session,
    records_for,
    session_roster,
    sessions_awaiting_finalization,
    set_record,
    start_session,
)
from app.features.scheduling.service import current_session, todays_sessions

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _hub(request: Request) -> EventHub:
    hub: EventHub = request.app.state.event_hub
    return hub


def _registry(request: Request) -> LiveSessionRegistry:
    registry: LiveSessionRegistry = request.app.state.live_sessions
    return registry


def _channels(request: Request) -> Channels:
    channels: Channels = request.app.state.channels
    return channels


def _publish_prompt(
    request: Request,
    principal: Principal,
    outcome: absence_automation.AutomationOutcome,
    attendance: AttendanceSession,
) -> None:
    """Spec §4.6: the drop prompt is an in-platform decision — a live alert plus a dashboard
    item, never an email."""
    prompt = outcome.prompt_created
    assert prompt is not None  # noqa: S101 - guarded by the caller
    drop_decisions.publish_prompt(_hub(request), prompt, university_id=principal.university.id)


async def _load(
    session: DBSession, principal: Principal, session_id: uuid.UUID
) -> AttendanceSession:
    attendance = await session.get(AttendanceSession, session_id)
    if attendance is None or not await can_manage(session, principal, attendance):
        # A session belonging to someone else is not this caller's business to distinguish from
        # one that does not exist.
        raise APIError(404, "session_not_found", "No such attendance session")
    return attendance


async def _describe(session: DBSession, attendance: AttendanceSession) -> AttendanceSessionResponse:
    course = await session.get(Course, attendance.course_id)
    sections = (
        await session.scalars(
            select(CourseSection).where(CourseSection.id.in_(attendance.section_ids))
        )
    ).all()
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
    return await _live_state(session, principal, attendance, settings, request)


@router.get("/sessions/{session_id}", response_model=LiveSessionResponse)
async def live_state(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
) -> LiveSessionResponse:
    attendance = await _load(session, principal, session_id)
    return await _live_state(session, principal, attendance, settings, request)


async def _live_state(
    session: DBSession,
    principal: Principal,
    attendance: AttendanceSession,
    settings: AppSettings,
    request: Request,
) -> LiveSessionResponse:
    roster = await session_roster(session, attendance)
    records = await records_for(session, attendance)
    recorded = {record.student_id for record in records}

    live = _registry(request).get(attendance.id)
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
        session=await _describe(session, attendance),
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


@router.post("/sessions/{session_id}/end", response_model=AttendanceSessionResponse)
async def end(
    session_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> AttendanceSessionResponse:
    """Stop the cameras. Nothing is decided yet — absences appear only at Finalize."""
    attendance = await _load(session, principal, session_id)
    await end_session(session, attendance, now=now)
    await session.commit()

    _registry(request).close(attendance.id)
    live_attendance.publish_session_state(
        _hub(request),
        attendance,
        present=await attendance_service.present_count(session, attendance),
        now=now,
    )
    return await _describe(session, attendance)


@router.get("/pending-finalization", response_model=list[PendingSessionResponse])
async def pending(principal: TeachingUser, session: DBSession) -> list[PendingSessionResponse]:
    """Ended sessions still waiting to be finalized (they leave the dashboard when they end)."""
    out = []
    for attendance in await sessions_awaiting_finalization(session, principal):
        described = await _describe(session, attendance)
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
    attendance = await _load(session, principal, session_id)
    absences = await finalize_session(session, attendance, principal, now=now)

    # Spec §4.6 runs on every absence that becomes FINAL, which is exactly here — in the same
    # transaction, so an absence and the decision it triggers cannot disagree.
    outcomes = await absence_automation.run_for_session(session, attendance, now=now)

    # Only once it is committed: send the notices (after the response), and tell the instructor
    # about any new drop prompt. A mail server being down must never roll back an absence.
    await notifications.commit_and_deliver(
        session,
        [item for outcome in outcomes for item in outcome.queued],
        sessionmaker=request.app.state.db.sessionmaker,
        channels=_channels(request),
        background=background,
    )
    for outcome in outcomes:
        if outcome.prompt_created is not None:
            _publish_prompt(request, principal, outcome, attendance)

    _registry(request).close(attendance.id)
    present = await attendance_service.present_count(session, attendance)
    live_attendance.publish_session_state(_hub(request), attendance, present=present, now=now)
    assert attendance.finalized_at is not None  # noqa: S101 - set by finalize_session
    return FinalizeResponse(
        session_id=attendance.id,
        present=present,
        absent=len(absences),
        finalized_at=attendance.finalized_at,
    )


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
    attendance = await _load(session, principal, session_id)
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
    live = _registry(request).get(attendance.id)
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
    attendance = await _load(session, principal, session_id)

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

    live = _registry(request).get(attendance.id)
    if live is not None:
        live.resolve_suggestion(student_id)
        if body.decision == "confirm":
            live.tracker.mark_externally(student_id)
    return await _live_state(session, principal, attendance, settings, request)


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
    attendance = await _load(session, principal, session_id)
    await confirm_ai_mark(session, attendance, principal, student_id=student_id, now=now)
    await session.commit()
    records = await records_for(session, attendance)
    return AttendanceRecordResponse.from_record(
        next(record for record in records if record.student_id == student_id)
    )
