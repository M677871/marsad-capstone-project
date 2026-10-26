"""Exam proctoring endpoints (spec §4.5, plan §9.3).

What is not here is as deliberate as what is: there is no endpoint that marks a student absent,
and none that decides an event is cheating. The grace window settles the register (the ticker
does it, or ending the exam early), and an instructor reviews each event by hand.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Request, status
from sqlalchemy import select

from app.core.deps import DBSession, Now, TeachingUser
from app.core.enums import ExamStatus, ProctoringReviewStatus
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.notifications import outbox as notifications
from app.core.notifications.channels import Channels
from app.core.rate_limit import FailureRateLimiter
from app.core.realtime.hub import EventHub
from app.core.reference.academic import CourseSection
from app.core.reference.people import Student
from app.core.schemas import SessionCourse, SessionSectionResponse
from app.features.absence_automation import decisions as drop_decisions
from app.features.proctoring import absences as exam_absences
from app.features.proctoring import live as live_proctoring
from app.features.proctoring import service as exam_service
from app.features.proctoring.clips import flags as clip_flags
from app.features.proctoring.clips import service as clip_service
from app.features.proctoring.clips.runtime import ClipRuntime
from app.features.proctoring.clips.schemas import CameraFeedResponse
from app.features.proctoring.live_state import LiveExamRegistry
from app.features.proctoring.models import ExamPreAttendance, ExamSession
from app.features.proctoring.schemas import (
    CameraCodeRequest,
    CameraTokenResponse,
    ExamAwaitingReviewResponse,
    ExamSessionResponse,
    ExamStudentResponse,
    IssuedCameraCode,
    LiveExamResponse,
    PairCameraRequest,
    PairedCameraResponse,
    ProctoringEventResponse,
    ReviewEventRequest,
    StartExamRequest,
)

router = APIRouter(prefix="/exams", tags=["exams"])


def _hub(request: Request) -> EventHub:
    hub: EventHub = request.app.state.event_hub
    return hub


def _exams(request: Request) -> LiveExamRegistry:
    registry: LiveExamRegistry = request.app.state.live_exams
    return registry


def _publish_prompts(
    request: Request, exam: ExamSession, fallout: exam_absences.AbsenceFallout
) -> None:
    """An exam absence can be the one that reaches the drop threshold (§4.6, D-AUTO-2).

    When it is, the instructor hears about it the same way as for a lecture: a live alert plus
    the dashboard item the prompt row already is.
    """
    for outcome in fallout.automation:
        if outcome.prompt_created is not None:
            drop_decisions.publish_prompt(
                _hub(request), outcome.prompt_created, university_id=exam.university_id
            )


def _channels(request: Request) -> Channels:
    channels: Channels = request.app.state.channels
    return channels


def _clips(request: Request) -> ClipRuntime:
    clips: ClipRuntime = request.app.state.clips
    return clips


async def _describe(session: DBSession, exam: ExamSession) -> ExamSessionResponse:
    counts = await exam_service.pre_attendance_counts(session, exam)
    sections = (
        await session.scalars(
            select(CourseSection).where(CourseSection.id.in_(exam.course_section_ids))
        )
    ).all()
    courses = await exam_service.courses_in(session, exam)
    return ExamSessionResponse(
        id=exam.id,
        status=exam.status,
        courses=[
            SessionCourse(id=c.id, course_code=c.course_code, course_name=c.course_name)
            for c in courses
        ],
        sections=[SessionSectionResponse.model_validate(s) for s in sections],
        start_time=exam.start_time,
        scheduled_end=exam.scheduled_end,
        grace_minutes=exam.grace_minutes,
        grace_closes_at=exam_service.grace_closes_at(exam),
        pre_attendance_closed_at=exam.pre_attendance_closed_at,
        ended_at=exam.ended_at,
        roster_count=sum(counts.values()),
        present_count=counts["present"],
        absent_count=counts["absent"],
        pending_count=counts["pending"],
        accepting_frames=exam.status is not ExamStatus.ENDED,
    )


async def _students(session: DBSession, exam: ExamSession) -> list[ExamStudentResponse]:
    rows = (
        await session.execute(
            select(ExamPreAttendance, Student)
            .join(Student, Student.id == ExamPreAttendance.student_id)
            .where(ExamPreAttendance.exam_session_id == exam.id)
            .order_by(Student.name)
        )
    ).all()
    courses = {c.id: c for c in await exam_service.courses_in(session, exam)}
    out = []
    for row, student in rows:
        course = courses.get(row.course_id)
        out.append(
            ExamStudentResponse(
                student_id=row.student_id,
                name=student.name,
                student_number=student.student_number,
                course=SessionCourse(
                    id=row.course_id,
                    course_code=course.course_code if course else "",
                    course_name=course.course_name if course else "",
                ),
                section_id=row.section_id,
                status=row.status,
                first_detected_at=row.first_detected_at,
                confidence=row.confidence,
                notified_at=row.notified_at,
            )
        )
    return out


async def _events(
    session: DBSession,
    exam: ExamSession,
    principal: Principal,
    *,
    unreviewed_only: bool = False,
) -> list[ProctoringEventResponse]:
    """Each event with its evidence clip, as far as this caller may see it."""
    rows = await exam_service.events_for(session, exam, unreviewed_only=unreviewed_only)
    views = await clip_service.views_for(session, principal, exam, [event for event, _ in rows])
    return [
        ProctoringEventResponse.from_event(event, student_name=name, clip=views.get(event.id))
        for event, name in rows
    ]


async def _live_state(
    session: DBSession, exam: ExamSession, request: Request, principal: Principal
) -> LiveExamResponse:
    live = _exams(request).get(exam.id)
    clips = _clips(request)
    feeds = await clip_flags.camera_feeds(session, exam, clips)
    return LiveExamResponse(
        exam=await _describe(session, exam),
        students=await _students(session, exam),
        events=await _events(session, exam, principal),
        cameras=sorted(live.cameras) if live else [],
        frames_processed=live.frames_processed if live else 0,
        camera_feeds=[CameraFeedResponse(camera_id=f.camera_id, label=f.label) for f in feeds],
        seated_student_ids=clip_flags.seated_students(live, clips),
    )


@router.post("", response_model=LiveExamResponse, status_code=status.HTTP_201_CREATED)
async def start(
    body: StartExamRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> LiveExamResponse:
    """Start an exam. Pre-attendance begins at once and runs for the grace window."""
    exam = await exam_service.start_exam(
        session,
        principal,
        section_ids=body.section_ids,
        duration_minutes=body.duration_minutes,
        grace_minutes=body.grace_minutes,
        now=now,
    )
    await session.commit()
    live_proctoring.publish_exam_state(_hub(request), exam, present=0, absent=0, now=now)
    return await _live_state(session, exam, request, principal)


@router.get("", response_model=list[ExamSessionResponse])
async def list_active(principal: TeachingUser, session: DBSession) -> list[ExamSessionResponse]:
    """Exams still running that this caller can see."""
    return [
        await _describe(session, exam)
        for exam in await exam_service.active_exams_for(session, principal)
    ]


@router.get("/awaiting-review", response_model=list[ExamAwaitingReviewResponse])
async def list_awaiting_review(
    principal: TeachingUser, session: DBSession
) -> list[ExamAwaitingReviewResponse]:
    """Ended exams this caller can see whose flags are not all reviewed yet."""
    return [
        ExamAwaitingReviewResponse(
            **(await _describe(session, exam)).model_dump(), unreviewed_count=count
        )
        for exam, count in await exam_service.ended_exams_awaiting_review(session, principal)
    ]


@router.get("/{exam_id}", response_model=LiveExamResponse)
async def get_exam(
    exam_id: uuid.UUID, principal: TeachingUser, session: DBSession, request: Request
) -> LiveExamResponse:
    exam = await exam_service.load_for(session, principal, exam_id)
    return await _live_state(session, exam, request, principal)


@router.post("/{exam_id}/close-grace", response_model=LiveExamResponse)
async def close_grace(
    exam_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    background: BackgroundTasks,
    now: Now,
) -> LiveExamResponse:
    """Settle pre-attendance now rather than waiting out the grace window.

    Everyone recognised becomes present, everyone else absent — and each absence gets its §4.5
    notice and goes through the §4.6 automation, exactly as when the ticker does it.
    """
    exam = await exam_service.load_for(session, principal, exam_id)
    result = await exam_service.close_grace_window(session, exam, now=now)
    fallout = await exam_absences.handle_absences(session, exam, result.absent, now=now)
    await notifications.commit_and_deliver(
        session,
        fallout.queued,
        sessionmaker=request.app.state.db.sessionmaker,
        channels=_channels(request),
        background=background,
    )

    _publish_prompts(request, exam, fallout)
    live_proctoring.publish_exam_state(
        _hub(request),
        exam,
        present=len(result.present),
        absent=len(result.absent),
        now=now,
    )
    return await _live_state(session, exam, request, principal)


@router.post("/{exam_id}/end", response_model=LiveExamResponse)
async def end(
    exam_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    background: BackgroundTasks,
    now: Now,
) -> LiveExamResponse:
    """End the exam. The post-exam report is available immediately afterwards."""
    exam = await exam_service.load_for(session, principal, exam_id)
    settling = exam.status is ExamStatus.PRE_ATTENDANCE

    absent: list[ExamPreAttendance] = []
    if settling:
        # Ending during the grace window still settles the register, or students who never
        # arrived would sit in `pending` for ever and never be told.
        result = await exam_service.close_grace_window(session, exam, now=now)
        absent = result.absent
    await exam_service.end_exam(session, exam, now=now)

    fallout = await exam_absences.handle_absences(session, exam, absent, now=now)
    await notifications.commit_and_deliver(
        session,
        fallout.queued,
        sessionmaker=request.app.state.db.sessionmaker,
        channels=_channels(request),
        background=background,
    )

    live = _exams(request).close(exam.id)
    if live is not None:
        live.watcher.close_all(now=now)
    _publish_prompts(request, exam, fallout)
    counts = await exam_service.pre_attendance_counts(session, exam)
    live_proctoring.publish_exam_state(
        _hub(request), exam, present=counts["present"], absent=counts["absent"], now=now
    )
    return await _live_state(session, exam, request, principal)


@router.get("/{exam_id}/events", response_model=list[ProctoringEventResponse])
async def list_events(
    exam_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    unreviewed_only: Annotated[bool, Query()] = False,
) -> list[ProctoringEventResponse]:
    exam = await exam_service.load_for(session, principal, exam_id)
    return await _events(session, exam, principal, unreviewed_only=unreviewed_only)


@router.patch("/{exam_id}/events/{event_id}", response_model=ProctoringEventResponse)
async def review(
    exam_id: uuid.UUID,
    event_id: uuid.UUID,
    body: ReviewEventRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> ProctoringEventResponse:
    """Confirm or dismiss an event. Only an instructor may (spec §4.5)."""
    exam = await exam_service.load_for(session, principal, exam_id)
    event = await exam_service.review_event(
        session,
        exam,
        principal,
        event_id=event_id,
        review_status=ProctoringReviewStatus(body.review_status),
        now=now,
    )
    # The decision also decides how long the evidence is kept (a dismissed flag's clip goes
    # sooner): same transaction, so the two can never disagree.
    await clip_service.apply_review(session, event, _clips(request).retention)
    await session.commit()
    student = await session.get(Student, event.student_id) if event.student_id else None
    views = await clip_service.views_for(session, principal, exam, [event])
    return ProctoringEventResponse.from_event(
        event, student_name=student.name if student else None, clip=views.get(event.id)
    )


# -- paired room cameras ------------------------------------------------------------------------


@router.post("/{exam_id}/camera-codes", response_model=IssuedCameraCode, status_code=201)
async def issue_code(
    exam_id: uuid.UUID,
    body: CameraCodeRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> IssuedCameraCode:
    """Mint a pairing code for an extra room camera. Shown once; only a hash is kept."""
    exam = await exam_service.load_for(session, principal, exam_id)
    if exam.status is ExamStatus.ENDED:
        raise APIError(409, "exam_ended", "That exam has already ended")
    settings = request.app.state.settings
    code = await exam_service.issue_camera_code(
        session,
        exam,
        principal,
        label=body.label,
        valid_minutes=settings.camera_code_minutes,
        now=now,
    )
    await session.commit()
    tokens = await exam_service.camera_tokens_for(session, exam, now=now)
    issued = next(token for token in tokens if token.label == body.label)
    return IssuedCameraCode(code=code, label=body.label, expires_at=issued.expires_at)


@router.get("/{exam_id}/camera-codes", response_model=list[CameraTokenResponse])
async def list_codes(
    exam_id: uuid.UUID, principal: TeachingUser, session: DBSession, now: Now
) -> list[CameraTokenResponse]:
    """The live codes for this exam. The codes themselves are not recoverable."""
    exam = await exam_service.load_for(session, principal, exam_id)
    return [
        CameraTokenResponse(
            id=token.id,
            label=token.label,
            expires_at=token.expires_at,
            created_at=token.created_at,
        )
        for token in await exam_service.camera_tokens_for(session, exam, now=now)
    ]


@router.post("/pair", response_model=PairedCameraResponse)
async def pair(
    body: PairCameraRequest, session: DBSession, now: Now, request: Request
) -> PairedCameraResponse:
    """Exchange a pairing code for the exam it belongs to.

    Unauthenticated on purpose: a tablet propped on a shelf has no SIS account. The code is the
    credential, and it buys exactly one thing — the right to stream frames into one exam.
    """
    key = request.client.host if request.client else "unknown"
    limiter: FailureRateLimiter = request.app.state.camera_pair_limiter
    if not limiter.admit(key):
        raise APIError(
            429,
            "too_many_attempts",
            "Too many pairing attempts from this device. Wait a few minutes and try again.",
            headers={"Retry-After": str(request.app.state.settings.camera_pair_window_seconds)},
        )
    exam, token = await exam_service.redeem_camera_code(session, body.code, now=now)
    limiter.reset(key)
    return PairedCameraResponse(
        exam_id=exam.id,
        label=token.label,
        status=exam.status,
        scheduled_end=exam.scheduled_end,
    )
