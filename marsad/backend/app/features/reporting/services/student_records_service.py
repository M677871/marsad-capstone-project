from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.absence_automation import state_machine as absence_automation
from app.features.reference import Course, Semester
from app.features.reporting.repositories import scope_repository, student_records_repository
from app.shared.middleware.authenticate import Principal
from app.shared.middleware.authorize import require_student_self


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
    """A student's own attendance, exam and absence record — and nobody else's."""
    student_id = require_student_self(principal).id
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
