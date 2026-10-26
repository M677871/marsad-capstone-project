"""Proctoring events and their review (spec §4.5): an instructor's decision, never the model's.

Every event a camera raised in an exam, and the one act that moves it out of `unreviewed`: a
person confirming or dismissing it.

Split out of `service.py` in refactor item R2, unchanged; `service.py` re-exports both functions.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    ProctoringReviewStatus,
)
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.reference.people import Student
from app.features.proctoring.models import (
    ExamSession,
    ProctoringEvent,
)


async def events_for(
    session: AsyncSession, exam: ExamSession, *, unreviewed_only: bool = False
) -> list[tuple[ProctoringEvent, str | None]]:
    """Every proctoring event in this exam, with the student's name where there is one."""
    statement = (
        select(ProctoringEvent, Student.name)
        .outerjoin(Student, Student.id == ProctoringEvent.student_id)
        .where(ProctoringEvent.exam_session_id == exam.id)
        .order_by(ProctoringEvent.timestamp.desc())
    )
    if unreviewed_only:
        statement = statement.where(
            ProctoringEvent.review_status == ProctoringReviewStatus.UNREVIEWED
        )
    return [(event, name) for event, name in (await session.execute(statement)).all()]


async def review_event(
    session: AsyncSession,
    exam: ExamSession,
    principal: Principal,
    *,
    event_id: uuid.UUID,
    review_status: ProctoringReviewStatus,
    now: datetime,
) -> ProctoringEvent:
    """Only an instructor moves an event out of `unreviewed` (spec §4.5).

    The system never declares that anybody cheated; it says "look at this", and a person decides.
    """
    event = await session.scalar(
        select(ProctoringEvent).where(
            ProctoringEvent.id == event_id, ProctoringEvent.exam_session_id == exam.id
        )
    )
    if event is None:
        raise APIError(404, "event_not_found", "No such proctoring event in this exam")
    if review_status is ProctoringReviewStatus.UNREVIEWED:
        raise APIError(422, "cannot_unreview", "An event cannot be returned to unreviewed")

    event.review_status = review_status
    event.reviewed_by = principal.sis_user_id
    event.reviewed_at = now
    await session.flush()
    return event
