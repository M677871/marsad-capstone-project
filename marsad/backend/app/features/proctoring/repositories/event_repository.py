"""Proctoring events: listing an exam's, finding one, finding the open one to close, saving."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ProctoringEventType, ProctoringReviewStatus
from app.core.reference.models.people import Student
from app.features.proctoring.models import ExamSession, ProctoringEvent


async def with_student_names(
    session: AsyncSession, exam: ExamSession, *, unreviewed_only: bool
) -> Sequence[Row[tuple[ProctoringEvent, str]]]:
    """Each event with its student's name (NULL for a flag with no seated student), newest first."""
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
    return (await session.execute(statement)).all()


async def in_exam(
    session: AsyncSession, exam: ExamSession, event_id: uuid.UUID
) -> ProctoringEvent | None:
    event: ProctoringEvent | None = await session.scalar(
        select(ProctoringEvent).where(
            ProctoringEvent.id == event_id, ProctoringEvent.exam_session_id == exam.id
        )
    )
    return event


async def open_for(
    session: AsyncSession,
    exam: ExamSession,
    student_id: uuid.UUID | None,
    event_type: str,
) -> ProctoringEvent | None:
    """The open event for this (student, condition), newest first."""
    event: ProctoringEvent | None = await session.scalar(
        select(ProctoringEvent)
        .where(
            ProctoringEvent.exam_session_id == exam.id,
            ProctoringEvent.student_id == student_id,
            ProctoringEvent.event_type == ProctoringEventType(event_type),
            ProctoringEvent.ended_at.is_(None),
        )
        .order_by(ProctoringEvent.timestamp.desc())
        .limit(1)
    )
    return event


def add(session: AsyncSession, event: ProctoringEvent) -> None:
    session.add(event)


async def flush(session: AsyncSession) -> None:
    await session.flush()
