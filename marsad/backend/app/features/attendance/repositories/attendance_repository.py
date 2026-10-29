"""Attendance records: what the model marked and what an instructor set, and the audit row."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog
from app.core.enums import AttendanceStatus
from app.core.reference.models.people import Student
from app.features.attendance.models import Attendance, AttendanceSession


async def record_for(
    session: AsyncSession, attendance: AttendanceSession, student_id: uuid.UUID
) -> Attendance | None:
    record: Attendance | None = await session.scalar(
        select(Attendance).where(
            Attendance.session_id == attendance.id, Attendance.student_id == student_id
        )
    )
    return record


async def recorded_student_ids(
    session: AsyncSession, attendance: AttendanceSession
) -> Sequence[uuid.UUID]:
    return (
        await session.scalars(
            select(Attendance.student_id).where(Attendance.session_id == attendance.id)
        )
    ).all()


async def with_students(
    session: AsyncSession, attendance: AttendanceSession
) -> Sequence[Row[tuple[Attendance, str, str]]]:
    """Each record with its student's name and number, by name."""
    return (
        await session.execute(
            select(Attendance, Student.name, Student.student_number)
            .join(Student, Student.id == Attendance.student_id)
            .where(Attendance.session_id == attendance.id)
            .order_by(Student.name)
        )
    ).all()


async def present_count(session: AsyncSession, attendance: AttendanceSession) -> int:
    return int(
        await session.scalar(
            select(func.count(Attendance.id)).where(
                Attendance.session_id == attendance.id,
                Attendance.status == AttendanceStatus.PRESENT,
            )
        )
        or 0
    )


def add(session: AsyncSession, record: Attendance) -> None:
    session.add(record)


def add_all(session: AsyncSession, records: Iterable[Attendance]) -> None:
    session.add_all(records)


def add_override_log(session: AsyncSession, row: ManualOverrideLog) -> None:
    session.add(row)
