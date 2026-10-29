"""An exam's proctoring events, and an instructor's review of one (spec §4.5)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.dependencies import DBSession, Now, TeachingUser
from app.core.enums import ProctoringReviewStatus
from app.features.proctoring.clips.services import clip_service
from app.features.proctoring.dependencies import get_clip_runtime
from app.features.proctoring.dto import ProctoringEventResponse, ReviewEventRequest
from app.features.proctoring.repositories import reference_repository
from app.features.proctoring.routes.exam_views import exam_events
from app.features.proctoring.services import exam_service

router = APIRouter(prefix="/exams", tags=["exams"])


@router.get("/{exam_id}/events", response_model=list[ProctoringEventResponse])
async def list_events(
    exam_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    unreviewed_only: Annotated[bool, Query()] = False,
) -> list[ProctoringEventResponse]:
    exam = await exam_service.load_for(session, principal, exam_id)
    return await exam_events(session, exam, principal, unreviewed_only=unreviewed_only)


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
    await clip_service.apply_review(session, event, get_clip_runtime(request).retention)
    await session.commit()
    student = (
        await reference_repository.student(session, event.student_id) if event.student_id else None
    )
    views = await clip_service.views_for(session, principal, exam, [event])
    return ProctoringEventResponse.from_event(
        event, student_name=student.name if student else None, clip=views.get(event.id)
    )
