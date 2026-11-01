"""Proctoring events and their review (spec §4.5): an instructor's decision, never the model's.

Every event a camera raised in an exam, and the one act that moves it out of `unreviewed`: a
person confirming or dismissing it.

Split out of `service.py` in refactor item R2, unchanged; `service.py` re-exports both functions.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    ProctoringReviewStatus,
)
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.proctoring.models import ExamSession, ProctoringEvent
from app.features.proctoring.repositories import event_repository


async def events_for(
    session: AsyncSession, exam: ExamSession, *, unreviewed_only: bool = False
) -> list[tuple[ProctoringEvent, str | None]]:
    """Every proctoring event in this exam, with the student's name where there is one."""
    return [
        (event, name)
        for event, name in await event_repository.with_student_names(
            session, exam, unreviewed_only=unreviewed_only
        )
    ]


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
    event = await event_repository.in_exam(session, exam, event_id)
    if event is None:
        raise APIError(404, "event_not_found", "No such proctoring event in this exam")
    if review_status is ProctoringReviewStatus.UNREVIEWED:
        raise APIError(422, "cannot_unreview", "An event cannot be returned to unreviewed")

    event.review_status = review_status
    event.reviewed_by = principal.sis_user_id
    event.reviewed_at = now
    await event_repository.flush(session)
    return event
