"""A student's own records (spec §4.1: students see only themselves). What it reads is in
`repositories/student_records_repository.py`; the rules every report follows are in
`report_service.py`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Role
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, Semester
from app.features.absence_automation import state_machine as absence_automation
from app.features.reporting.repositories import scope_repository, student_records_repository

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

    enrolled = await student_records_repository.enrolled_courses(session, student_id)

    for course, semester in enrolled:
        absences = await absence_automation.final_absence_count(
            session, student_id=student_id, course_id=course.id, semester_id=semester.id
        )
        occasions = await scope_repository.settled_occasions(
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

    rows = await student_records_repository.final_attendance(session, student_id)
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

    exam_rows = await student_records_repository.settled_exams(session, student_id)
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
