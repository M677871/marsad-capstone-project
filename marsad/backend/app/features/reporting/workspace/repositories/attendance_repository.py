"""Attendance sessions and their records, as the workspace reads them."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    AttendanceStatus,
    PreAttendanceStatus,
)
from app.features.attendance import Attendance, AttendanceSession
from app.features.proctoring import ExamPreAttendance

if TYPE_CHECKING:
    from app.features.reporting.workspace.services.report_filters import ReportScope


async def sessions_in_scope(
    session: AsyncSession, scope: ReportScope, *, use_dates: bool = True
) -> list[AttendanceSession]:
    """Attendance sessions of the course covering one of the scope's sections, oldest first."""
    statement = select(AttendanceSession).where(
        AttendanceSession.course_id == scope.course.id,
        AttendanceSession.university_id == scope.course.university_id,
    )
    if use_dates and scope.date_from:
        statement = statement.where(AttendanceSession.session_date >= scope.date_from)
    if use_dates and scope.date_to:
        statement = statement.where(AttendanceSession.session_date <= scope.date_to)
    wanted = set(scope.section_ids)
    found = await session.scalars(statement.order_by(AttendanceSession.start_time))
    return [attendance for attendance in found if wanted.intersection(attendance.section_ids)]


async def attendance_session(
    session: AsyncSession, session_id: uuid.UUID
) -> AttendanceSession | None:
    return await session.get(AttendanceSession, session_id)


async def attendance_records(
    session: AsyncSession,
    session_ids: Collection[uuid.UUID],
    student_ids: Collection[uuid.UUID],
) -> dict[tuple[uuid.UUID, uuid.UUID], Attendance]:
    """The records for these students in these sessions, keyed (student, session)."""
    if not session_ids or not student_ids:
        return {}
    rows = await session.scalars(
        select(Attendance).where(
            Attendance.session_id.in_(session_ids), Attendance.student_id.in_(student_ids)
        )
    )
    return {(record.student_id, record.session_id): record for record in rows}


async def session_tallies(
    session: AsyncSession, session_ids: Collection[uuid.UUID], section_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, dict[AttendanceStatus, int]]:
    """Present and absent records per session, counting only the given sections' students."""
    if not session_ids:
        return {}
    rows = await session.execute(
        select(Attendance.session_id, Attendance.status, func.count(Attendance.id))
        .where(Attendance.session_id.in_(session_ids), Attendance.section_id.in_(section_ids))
        .group_by(Attendance.session_id, Attendance.status)
    )
    tallies: dict[uuid.UUID, dict[AttendanceStatus, int]] = defaultdict(dict)
    for session_id, status, count in rows.tuples():
        tallies[session_id][status] = int(count)
    return tallies


async def present_counts(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Present records in finalized sessions of this course this semester."""
    rows = await session.execute(
        select(Attendance.student_id, func.count(Attendance.id))
        .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
        .where(
            Attendance.student_id.in_(student_ids),
            Attendance.status == AttendanceStatus.PRESENT,
            Attendance.section_id.in_(scope.course_section_ids),
            AttendanceSession.course_id == scope.course.id,
            AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
        )
        .group_by(Attendance.student_id)
    )
    return {student_id: int(count) for student_id, count in rows.tuples()}


async def last_seen(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, datetime]:
    """The latest time each student was recorded present: finalized sessions and settled exams
    only, because only final records are reported."""
    lectures = await session.execute(
        select(Attendance.student_id, func.max(Attendance.timestamp))
        .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
        .where(
            Attendance.student_id.in_(student_ids),
            Attendance.status == AttendanceStatus.PRESENT,
            Attendance.section_id.in_(scope.course_section_ids),
            AttendanceSession.course_id == scope.course.id,
            AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
        )
        .group_by(Attendance.student_id)
    )
    exams = await session.execute(
        select(ExamPreAttendance.student_id, func.max(ExamPreAttendance.first_detected_at))
        .where(
            ExamPreAttendance.student_id.in_(student_ids),
            ExamPreAttendance.course_id == scope.course.id,
            ExamPreAttendance.section_id.in_(scope.course_section_ids),
            ExamPreAttendance.status == PreAttendanceStatus.PRESENT,
        )
        .group_by(ExamPreAttendance.student_id)
    )
    latest: dict[uuid.UUID, datetime] = {}
    for student_id, when in [*lectures.tuples(), *exams.tuples()]:
        if when is not None and (student_id not in latest or when > latest[student_id]):
            latest[student_id] = when
    return latest
