import uuid
from typing import Annotated

from fastapi import Query, Request

from app.features.proctoring.clips.services import clip_service
from app.features.proctoring.controllers.exam_views import exam_events
from app.features.proctoring.dependencies import get_clip_runtime
from app.features.proctoring.dto import ProctoringEventResponse, ReviewEventRequest
from app.features.proctoring.enums.proctoring_enums import ProctoringReviewStatus
from app.features.proctoring.services import exam_service
from app.shared.dependencies import DBSession, Now
from app.shared.middleware.authorize import TeachingUser


async def list_events(
    exam_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    unreviewed_only: Annotated[bool, Query()] = False,
) -> list[ProctoringEventResponse]:
    exam = await exam_service.load_for(session, principal, exam_id)
    return await exam_events(session, exam, principal, unreviewed_only=unreviewed_only)


async def review(
    exam_id: uuid.UUID,
    event_id: uuid.UUID,
    body: ReviewEventRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> ProctoringEventResponse:
    """Confirm or dismiss an event."""
    exam, event = await clip_service.review(
        session,
        principal,
        exam_id,
        event_id=event_id,
        review_status=ProctoringReviewStatus(body.review_status),
        retention=get_clip_runtime(request).retention,
        now=now,
    )
    student = await exam_service.student(session, event.student_id) if event.student_id else None
    views = await clip_service.views_for(session, principal, exam, [event])
    return ProctoringEventResponse.from_event(
        event, student_name=student.name if student else None, clip=views.get(event.id)
    )
