"""Exam proctoring endpoints (spec §4.5, plan §9.3).

What is not here is as deliberate as what is: there is no endpoint that marks a student absent,
and none that decides an event is cheating. The grace window settles the register (the ticker
does it, or ending the exam early), and an instructor reviews each event by hand.
"""

import uuid

from fastapi import APIRouter, BackgroundTasks, Request, status

from app.core.dependencies import (
    DBSession,
    Now,
    TeachingUser,
    get_channels,
    get_event_hub,
    get_sessionmaker,
)
from app.core.enums import ExamStatus
from app.core.notifications import outbox as notifications
from app.features.proctoring.dependencies import get_live_exams
from app.features.proctoring.dto import (
    ExamAwaitingReviewResponse,
    ExamSessionResponse,
    LiveExamResponse,
    StartExamRequest,
)
from app.features.proctoring.models import ExamPreAttendance
from app.features.proctoring.routes.exam_views import (
    describe_exam,
    live_exam_response,
    publish_drop_prompts,
)
from app.features.proctoring.services import exam_absence_service as exam_absences
from app.features.proctoring.services import exam_service
from app.features.proctoring.services import live_proctoring_service as live_proctoring

router = APIRouter(prefix="/exams", tags=["exams"])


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
    live_proctoring.publish_exam_state(get_event_hub(request), exam, present=0, absent=0, now=now)
    return await live_exam_response(session, exam, request, principal)


@router.get("", response_model=list[ExamSessionResponse])
async def list_active(principal: TeachingUser, session: DBSession) -> list[ExamSessionResponse]:
    """Exams still running that this caller can see."""
    return [
        await describe_exam(session, exam)
        for exam in await exam_service.active_exams_for(session, principal)
    ]


@router.get("/awaiting-review", response_model=list[ExamAwaitingReviewResponse])
async def list_awaiting_review(
    principal: TeachingUser, session: DBSession
) -> list[ExamAwaitingReviewResponse]:
    """Ended exams this caller can see whose flags are not all reviewed yet."""
    return [
        ExamAwaitingReviewResponse(
            **(await describe_exam(session, exam)).model_dump(), unreviewed_count=count
        )
        for exam, count in await exam_service.ended_exams_awaiting_review(session, principal)
    ]


@router.get("/{exam_id}", response_model=LiveExamResponse)
async def get_exam(
    exam_id: uuid.UUID, principal: TeachingUser, session: DBSession, request: Request
) -> LiveExamResponse:
    exam = await exam_service.load_for(session, principal, exam_id)
    return await live_exam_response(session, exam, request, principal)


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
        sessionmaker=get_sessionmaker(request),
        channels=get_channels(request),
        background=background,
    )

    publish_drop_prompts(request, exam, fallout)
    live_proctoring.publish_exam_state(
        get_event_hub(request),
        exam,
        present=len(result.present),
        absent=len(result.absent),
        now=now,
    )
    return await live_exam_response(session, exam, request, principal)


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
        sessionmaker=get_sessionmaker(request),
        channels=get_channels(request),
        background=background,
    )

    live = get_live_exams(request).close(exam.id)
    if live is not None:
        live.watcher.close_all(now=now)
    publish_drop_prompts(request, exam, fallout)
    counts = await exam_service.pre_attendance_counts(session, exam)
    live_proctoring.publish_exam_state(
        get_event_hub(request), exam, present=counts["present"], absent=counts["absent"], now=now
    )
    return await live_exam_response(session, exam, request, principal)
