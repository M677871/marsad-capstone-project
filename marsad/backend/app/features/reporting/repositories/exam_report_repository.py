"""What the post-exam report reads (spec §4.7 A)."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.services.principal import Principal
from app.core.reference.models.people import Student
from app.features.proctoring import ExamPreAttendance, ExamSession, ProctoringEvent
from app.features.reporting.repositories.scope_repository import visible_section_ids


async def register(
    session: AsyncSession, principal: Principal, exam: ExamSession
) -> Sequence[Row[tuple[ExamPreAttendance, Student]]]:
    """The exam's register rows in the caller's sections, with each student, by name."""
    return (
        await session.execute(
            select(ExamPreAttendance, Student)
            .join(Student, Student.id == ExamPreAttendance.student_id)
            .where(
                ExamPreAttendance.exam_session_id == exam.id,
                ExamPreAttendance.section_id.in_(visible_section_ids(principal)),
            )
            .order_by(Student.name)
        )
    ).all()


async def events(
    session: AsyncSession, exam: ExamSession
) -> Sequence[Row[tuple[ProctoringEvent, Student]]]:
    """Every event of the exam in time order, with its student when one was identified."""
    return (
        await session.execute(
            select(ProctoringEvent, Student)
            .outerjoin(Student, Student.id == ProctoringEvent.student_id)
            .where(ProctoringEvent.exam_session_id == exam.id)
            .order_by(ProctoringEvent.timestamp)
        )
    ).all()
