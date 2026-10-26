"""Spec §4.7 B: the daily absence digest. Moved verbatim from `services/reporting_service.py`
(docs/ARCHITECTURE_REFACTOR.md R6); the rules every report follows are in `service.py`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    AttendanceStatus,
)
from app.core.identity.principal import Principal
from app.core.reference.academic import Course
from app.core.reference.people import Student
from app.features.attendance.models import Attendance, AttendanceSession

# -- scoping ------------------------------------------------------------------------------------
from app.features.reporting.scope import (
    _course_in_scope,
    _visible_section_ids,
)

# -- B. the daily absence digest (spec §4.7 B) ----------------------------------------------------


@dataclass
class DigestAbsence:
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    session_id: uuid.UUID
    start_time: object
    #: What put this row here: the AI never writes an absence, so this is always a person.
    marked_by: str


@dataclass
class DailyDigest:
    course: Course
    day: date
    absences: list[DigestAbsence] = field(default_factory=list)
    sessions_finalized: int = 0
    #: Sessions held that day that nobody has finalized yet. Absences do not exist until
    #: Finalize (D3), so without this number an empty digest could equally mean "nobody was
    #: absent" or "you have not finished taking attendance" (D-REP-4).
    sessions_awaiting_finalization: int = 0


async def daily_digest(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, day: date
) -> DailyDigest:
    """Who was absent in this course on this day (spec §4.7 B)."""
    course = await _course_in_scope(session, principal, course_id)
    digest = DailyDigest(course=course, day=day)

    counts = (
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
    for status, count in counts:
        if status is AttendanceSessionStatus.FINALIZED:
            digest.sessions_finalized = int(count)
        else:
            digest.sessions_awaiting_finalization += int(count)

    rows = (
        await session.execute(
            select(Attendance, Student, AttendanceSession.start_time)
            .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
            .join(Student, Student.id == Attendance.student_id)
            .where(
                AttendanceSession.course_id == course_id,
                AttendanceSession.session_date == day,
                AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
                Attendance.status == AttendanceStatus.ABSENT,
                Attendance.section_id.in_(_visible_section_ids(principal)),
            )
            .order_by(Student.name)
        )
    ).all()

    digest.absences = [
        DigestAbsence(
            student_id=student.id,
            name=student.name,
            student_number=student.student_number,
            section_id=row.section_id,
            session_id=row.session_id,
            start_time=start_time,
            marked_by=row.marked_by,
        )
        for row, student, start_time in rows
    ]
    return digest
