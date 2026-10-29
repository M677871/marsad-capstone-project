"""Exam sessions: finding, listing, locking and saving them."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ExamStatus, ProctoringReviewStatus
from app.core.identity.services.principal import Principal
from app.features.proctoring.models import ExamSession, ProctoringEvent


async def get(session: AsyncSession, exam_id: uuid.UUID) -> ExamSession | None:
    return await session.get(ExamSession, exam_id)


async def running_in_university(session: AsyncSession, principal: Principal) -> list[ExamSession]:
    """The university's exams that have not ended, newest first."""
    statement = (
        select(ExamSession)
        .where(
            ExamSession.university_id == principal.university.id,
            ExamSession.status != ExamStatus.ENDED,
        )
        .order_by(ExamSession.start_time.desc())
    )
    return list((await session.scalars(statement)).all())


async def ended_with_unreviewed(
    session: AsyncSession, principal: Principal
) -> list[Row[tuple[ExamSession, int]]]:
    """The university's ended exams that still hold unreviewed events, with how many."""
    unreviewed = (
        select(ProctoringEvent.exam_session_id.label("exam_id"), func.count().label("unreviewed"))
        .where(ProctoringEvent.review_status == ProctoringReviewStatus.UNREVIEWED)
        .group_by(ProctoringEvent.exam_session_id)
        .subquery()
    )
    statement = (
        select(ExamSession, unreviewed.c.unreviewed)
        .join(unreviewed, unreviewed.c.exam_id == ExamSession.id)
        .where(
            ExamSession.university_id == principal.university.id,
            ExamSession.status == ExamStatus.ENDED,
        )
        .order_by(ExamSession.ended_at.desc())
    )
    return list((await session.execute(statement)).all())


async def grace_open_for_update(session: AsyncSession) -> list[ExamSession]:
    """Exams still in pre-attendance, row-locked (skipping ones another tick holds)."""
    return list(
        await session.scalars(
            select(ExamSession)
            .where(ExamSession.status == ExamStatus.PRE_ATTENDANCE)
            .with_for_update(skip_locked=True)
        )
    )


async def overdue_for_update(session: AsyncSession, *, now: datetime) -> list[ExamSession]:
    """Running exams past their scheduled end, row-locked (skipping ones another tick holds)."""
    return list(
        await session.scalars(
            select(ExamSession)
            .where(
                ExamSession.status.in_([ExamStatus.PRE_ATTENDANCE, ExamStatus.MONITORING]),
                ExamSession.scheduled_end <= now,
            )
            .with_for_update(skip_locked=True)
        )
    )


def add(session: AsyncSession, exam: ExamSession) -> None:
    session.add(exam)


async def flush(session: AsyncSession) -> None:
    await session.flush()
