"""A student's own records (spec §4.1: students see only themselves). Moved verbatim from
`services/reporting_service.py` (docs/ARCHITECTURE_REFACTOR.md R6); the rules every report
follows are in `service.py`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    EnrollmentStatus,
    PreAttendanceStatus,
    Role,
)
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.reference.academic import Course, CourseSection, SectionEnrollment, Semester
from app.features.absence_automation import state_machine as absence_automation
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.proctoring.models import ExamPreAttendance, ExamSession

# -- scoping ------------------------------------------------------------------------------------
from app.features.reporting.scope import (
    _settled_occasions,
)

# -- the student's own records (spec §4.1: students see only themselves) --------------------------


@dataclass
class StudentCourseRecord:
    course: Course
    semester: Semester
    absences: int
    occasions: int
    attendance_rate: float | None


@dataclass
class StudentAttendanceRow:
    session_id: uuid.UUID
    course_code: str
    session_date: date
    start_time: object
    status: str


@dataclass
class StudentExamRow:
    exam_id: uuid.UUID
    course_code: str
    start_time: object
    status: str
    first_detected_at: object | None


@dataclass
class StudentRecords:
    courses: list[StudentCourseRecord] = field(default_factory=list)
    sessions: list[StudentAttendanceRow] = field(default_factory=list)
    exams: list[StudentExamRow] = field(default_factory=list)


async def student_records(session: AsyncSession, principal: Principal) -> StudentRecords:
    """A student's own attendance, exam and absence record — and nobody else's.

    Scoped by `principal.student.id` taken from the verified token, never from a parameter, so
    there is no id for a caller to change. Only final records appear: a draft session is the
    instructor's working copy, and a student seeing a provisional "absent" that later became
    present would be told something untrue about themselves.
    """
    if principal.role is not Role.STUDENT or principal.student is None:
        raise APIError(403, "not_a_student", "This view is a student's own record")
    student_id = principal.student.id
    records = StudentRecords()

    enrolled = (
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

    for course, semester in enrolled:
        absences = await absence_automation.final_absence_count(
            session, student_id=student_id, course_id=course.id, semester_id=semester.id
        )
        occasions = await _settled_occasions(
            session, student_id=student_id, course_id=course.id, semester_id=semester.id
        )
        records.courses.append(
            StudentCourseRecord(
                course=course,
                semester=semester,
                absences=absences,
                occasions=occasions,
                attendance_rate=(
                    round((occasions - absences) / occasions, 4) if occasions else None
                ),
            )
        )

    rows = (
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
    records.sessions = [
        StudentAttendanceRow(
            session_id=attendance.id,
            course_code=course.course_code,
            session_date=attendance.session_date,
            start_time=attendance.start_time,
            status=row.status.value,
        )
        for row, attendance, course in rows
    ]

    exam_rows = (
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
    records.exams = [
        StudentExamRow(
            exam_id=exam.id,
            course_code=course.course_code,
            start_time=exam.start_time,
            status=row.status.value,
            first_detected_at=row.first_detected_at,
        )
        for row, exam, course in exam_rows
    ]
    return records
