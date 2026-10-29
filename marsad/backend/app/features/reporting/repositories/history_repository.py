"""What the historical dashboard reads (spec §4.7 D)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AttendanceStatus
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, CourseSection, Semester
from app.features.attendance import Attendance, AttendanceSession
from app.features.proctoring import ExamSession, ProctoringEvent
from app.features.reporting.repositories.scope_repository import visible_section_ids


async def semesters_and_courses(
    session: AsyncSession, principal: Principal
) -> Sequence[Row[tuple[Semester, Course]]]:
    """Each (semester, course) the caller can see a section of, newest semester first."""
    return (
        await session.execute(
            select(Semester, Course)
            .join(CourseSection, CourseSection.semester_id == Semester.id)
            .join(Course, Course.id == CourseSection.course_id)
            .where(CourseSection.id.in_(visible_section_ids(principal)))
            .distinct()
            .order_by(Semester.start_date.desc(), Course.course_code)
        )
    ).all()


async def section_ids(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, semester_id: uuid.UUID
) -> set[uuid.UUID]:
    """The caller's sections of this course in this semester."""
    return set(
        (
            await session.scalars(
                select(CourseSection.id).where(
                    CourseSection.course_id == course_id,
                    CourseSection.semester_id == semester_id,
                    CourseSection.id.in_(visible_section_ids(principal)),
                )
            )
        ).all()
    )


async def exams_in_university(session: AsyncSession, principal: Principal) -> Sequence[ExamSession]:
    """Every exam of the caller's university, newest first."""
    return (
        await session.scalars(
            select(ExamSession)
            .where(ExamSession.university_id == principal.university.id)
            .order_by(ExamSession.start_time.desc())
        )
    ).all()


async def flagged_student_count(session: AsyncSession, exam: ExamSession) -> int | None:
    """How many identified students the exam's events name."""
    flagged: int | None = await session.scalar(
        select(func.count(func.distinct(ProctoringEvent.student_id))).where(
            ProctoringEvent.exam_session_id == exam.id,
            ProctoringEvent.student_id.is_not(None),
        )
    )
    return flagged


async def sessions_of_course(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID
) -> Sequence[AttendanceSession]:
    """Every attendance session of this course in the caller's university, newest first."""
    return (
        await session.scalars(
            select(AttendanceSession)
            .where(
                AttendanceSession.course_id == course_id,
                AttendanceSession.university_id == principal.university.id,
            )
            .order_by(AttendanceSession.start_time.desc())
        )
    ).all()


async def mark_counts(
    session: AsyncSession, principal: Principal, attendance: AttendanceSession
) -> Sequence[Row[tuple[AttendanceStatus, int]]]:
    """How many of the session's marks in the caller's sections are in each status."""
    return (
        await session.execute(
            select(Attendance.status, func.count(Attendance.id))
            .where(
                Attendance.session_id == attendance.id,
                Attendance.section_id.in_(visible_section_ids(principal)),
            )
            .group_by(Attendance.status)
        )
    ).all()
