from __future__ import annotations

import uuid
from collections.abc import Collection

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    PreAttendanceStatus,
)
from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, CourseSection, Semester
from app.features.attendance import Attendance, AttendanceSession
from app.features.proctoring import ExamPreAttendance


def visible_section_ids(principal: Principal) -> Select[tuple[uuid.UUID]]:
    """The sections this caller may see, as a subquery for the reports to filter on."""
    return select(visible_sections(principal).subquery().c.id)


async def course(session: AsyncSession, course_id: uuid.UUID) -> Course | None:
    return await session.get(Course, course_id)


async def course_visible(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> bool | None:
    """Whether the caller can see any section of this course."""
    visible: bool | None = await session.scalar(
        select(
            select(CourseSection.id)
            .where(
                CourseSection.course_id == course_id,
                CourseSection.id.in_(visible_section_ids(principal)),
            )
            .exists()
        )
    )
    return visible


async def semester(session: AsyncSession, semester_id: uuid.UUID) -> Semester | None:
    return await session.get(Semester, semester_id)


async def settled_occasions_by_student(
    session: AsyncSession,
    *,
    student_ids: Collection[uuid.UUID],
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
) -> dict[uuid.UUID, int]:
    """How many times each student's attendance was actually decided, in this course."""
    wanted = list(dict.fromkeys(student_ids))
    counts = dict.fromkeys(wanted, 0)
    if not wanted:
        return counts
    lectures = (
        select(Attendance.student_id, func.count(Attendance.id))
        .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
        .join(CourseSection, CourseSection.id == Attendance.section_id)
        .where(
            Attendance.student_id.in_(wanted),
            AttendanceSession.course_id == course_id,
            AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
            CourseSection.semester_id == semester_id,
        )
        .group_by(Attendance.student_id)
    )
    exams = (
        select(ExamPreAttendance.student_id, func.count(ExamPreAttendance.id))
        .join(CourseSection, CourseSection.id == ExamPreAttendance.section_id)
        .where(
            ExamPreAttendance.student_id.in_(wanted),
            ExamPreAttendance.course_id == course_id,
            ExamPreAttendance.status.in_([PreAttendanceStatus.PRESENT, PreAttendanceStatus.ABSENT]),
            CourseSection.semester_id == semester_id,
        )
        .group_by(ExamPreAttendance.student_id)
    )
    for statement in (lectures, exams):
        for student_id, number in (await session.execute(statement)).tuples():
            counts[student_id] += int(number)
    return counts


async def settled_occasions(
    session: AsyncSession, *, student_id: uuid.UUID, course_id: uuid.UUID, semester_id: uuid.UUID
) -> int:
    """One student's entry of `settled_occasions_by_student`."""
    counts = await settled_occasions_by_student(
        session, student_ids=[student_id], course_id=course_id, semester_id=semester_id
    )
    return counts[student_id]
