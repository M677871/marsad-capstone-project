"""What a student's own record reads (spec §4.1: students see only themselves)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    EnrollmentStatus,
    PreAttendanceStatus,
)
from app.core.reference.models.academic import Course, CourseSection, SectionEnrollment, Semester
from app.features.attendance import Attendance, AttendanceSession
from app.features.proctoring import ExamPreAttendance, ExamSession


async def enrolled_courses(
    session: AsyncSession, student_id: uuid.UUID
) -> Sequence[Row[tuple[Course, Semester]]]:
    """Each (course, semester) the student is enrolled in, newest semester first."""
    return (
        await session.execute(
            select(Course, Semester)
            .join(CourseSection, CourseSection.course_id == Course.id)
            .join(Semester, Semester.id == CourseSection.semester_id)
            .join(SectionEnrollment, SectionEnrollment.section_id == CourseSection.id)
            .where(
                SectionEnrollment.student_id == student_id,
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
            .distinct()
            .order_by(Semester.start_date.desc(), Course.course_code)
        )
    ).all()


async def final_attendance(
    session: AsyncSession, student_id: uuid.UUID
) -> Sequence[Row[tuple[Attendance, AttendanceSession, Course]]]:
    """The student's marks in finalized sessions, newest first."""
    return (
        await session.execute(
            select(Attendance, AttendanceSession, Course)
            .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
            .join(Course, Course.id == AttendanceSession.course_id)
            .where(
                Attendance.student_id == student_id,
                AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
            )
            .order_by(AttendanceSession.start_time.desc())
        )
    ).all()


async def settled_exams(
    session: AsyncSession, student_id: uuid.UUID
) -> Sequence[Row[tuple[ExamPreAttendance, ExamSession, Course]]]:
    """The student's exam register rows that are no longer pending, newest first."""
    return (
        await session.execute(
            select(ExamPreAttendance, ExamSession, Course)
            .join(ExamSession, ExamSession.id == ExamPreAttendance.exam_session_id)
            .join(Course, Course.id == ExamPreAttendance.course_id)
            .where(
                ExamPreAttendance.student_id == student_id,
                ExamPreAttendance.status != PreAttendanceStatus.PENDING,
            )
            .order_by(ExamSession.start_time.desc())
        )
    ).all()
