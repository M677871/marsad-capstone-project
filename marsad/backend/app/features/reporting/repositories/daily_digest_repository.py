"""What the daily absence digest reads (spec §4.7 B)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    AttendanceStatus,
)
from app.core.identity.services.principal import Principal
from app.core.reference.models.people import Student
from app.features.attendance import Attendance, AttendanceSession
from app.features.reporting.repositories.scope_repository import visible_section_ids


async def session_counts(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, day: date
) -> Sequence[Row[tuple[AttendanceSessionStatus, int]]]:
    """How many of the course's sessions that day are in each status."""
    return (
        await session.execute(
            select(AttendanceSession.status, func.count(AttendanceSession.id))
            .where(
                AttendanceSession.course_id == course_id,
                AttendanceSession.session_date == day,
                AttendanceSession.university_id == principal.university.id,
            )
            .group_by(AttendanceSession.status)
        )
    ).all()


async def absences(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, day: date
) -> Sequence[Row[tuple[Attendance, Student, datetime]]]:
    """The final absences that day in the caller's sections of this course, by name."""
    return (
        await session.execute(
            select(Attendance, Student, AttendanceSession.start_time)
            .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
            .join(Student, Student.id == Attendance.student_id)
            .where(
                AttendanceSession.course_id == course_id,
                AttendanceSession.session_date == day,
                AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
                Attendance.status == AttendanceStatus.ABSENT,
                Attendance.section_id.in_(visible_section_ids(principal)),
            )
            .order_by(Student.name)
        )
    ).all()
