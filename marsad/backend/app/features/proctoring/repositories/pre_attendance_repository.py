"""An exam's register: one row per student, pending until the grace window settles it."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import PreAttendanceStatus
from app.core.reference.models.people import Student
from app.features.proctoring.models import ExamPreAttendance, ExamSession


async def for_student(
    session: AsyncSession, exam: ExamSession, student_id: uuid.UUID
) -> ExamPreAttendance | None:
    row: ExamPreAttendance | None = await session.scalar(
        select(ExamPreAttendance).where(
            ExamPreAttendance.exam_session_id == exam.id,
            ExamPreAttendance.student_id == student_id,
        )
    )
    return row


async def for_update(session: AsyncSession, exam: ExamSession) -> list[ExamPreAttendance]:
    """The whole register, row-locked while the grace window settles it."""
    return list(
        await session.scalars(
            select(ExamPreAttendance)
            .where(ExamPreAttendance.exam_session_id == exam.id)
            .with_for_update()
        )
    )


async def status_counts(
    session: AsyncSession, exam: ExamSession
) -> Sequence[Row[tuple[PreAttendanceStatus, int]]]:
    return (
        await session.execute(
            select(ExamPreAttendance.status, func.count(ExamPreAttendance.id))
            .where(ExamPreAttendance.exam_session_id == exam.id)
            .group_by(ExamPreAttendance.status)
        )
    ).all()


async def with_students(
    session: AsyncSession, exam: ExamSession
) -> Sequence[Row[tuple[ExamPreAttendance, Student]]]:
    return (
        await session.execute(
            select(ExamPreAttendance, Student)
            .join(Student, Student.id == ExamPreAttendance.student_id)
            .where(ExamPreAttendance.exam_session_id == exam.id)
            .order_by(Student.name)
        )
    ).all()


async def detected_student_ids(session: AsyncSession, exam: ExamSession) -> set[uuid.UUID]:
    """Who has already been recognised in this exam (a camera re-opening the exam starts there)."""
    return set(
        (
            await session.scalars(
                select(ExamPreAttendance.student_id).where(
                    ExamPreAttendance.exam_session_id == exam.id,
                    ExamPreAttendance.first_detected_at.is_not(None),
                )
            )
        ).all()
    )


def add_pending(session: AsyncSession, exam: ExamSession, roster: Iterable[Any]) -> None:
    """A `pending` row per roster entry (each has student_id, course_id and section_id)."""
    session.add_all(
        ExamPreAttendance(
            exam_session_id=exam.id,
            student_id=entry.student_id,
            course_id=entry.course_id,
            section_id=entry.section_id,
            status=PreAttendanceStatus.PENDING,
        )
        for entry in roster
    )


def add_all(session: AsyncSession, rows: Iterable[ExamPreAttendance]) -> None:
    session.add_all(rows)


async def sections_of_students(
    session: AsyncSession, exam: ExamSession, student_ids: set[uuid.UUID]
) -> dict[uuid.UUID, uuid.UUID]:
    """Each of these students' own section in this exam."""
    rows = await session.execute(
        select(ExamPreAttendance.student_id, ExamPreAttendance.section_id).where(
            ExamPreAttendance.exam_session_id == exam.id,
            ExamPreAttendance.student_id.in_(student_ids),
        )
    )
    return {student_id: section_id for student_id, section_id in rows.tuples()}


async def roster_entry_id(
    session: AsyncSession, exam: ExamSession, student_id: uuid.UUID
) -> uuid.UUID | None:
    """The student's register row in this exam, if they are sitting it."""
    entry_id: uuid.UUID | None = await session.scalar(
        select(ExamPreAttendance.id).where(
            ExamPreAttendance.exam_session_id == exam.id,
            ExamPreAttendance.student_id == student_id,
        )
    )
    return entry_id
