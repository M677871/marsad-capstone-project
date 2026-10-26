"""Spec §4.7 D: the historical dashboard. Moved verbatim from `services/reporting_service.py`
(docs/ARCHITECTURE_REFACTOR.md R6); the rules every report follows are in `service.py`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceStatus,
)
from app.core.identity.principal import Principal
from app.core.reference.academic import Course, CourseSection, Semester
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.proctoring import service as exam_service
from app.features.proctoring.models import ExamSession, ProctoringEvent

# -- scoping ------------------------------------------------------------------------------------
from app.features.reporting.scope import (
    _course_in_scope,
    _semester_in_scope,
    _visible_section_ids,
)

# -- D. the historical dashboard (spec §4.7 D) ----------------------------------------------------


@dataclass
class PastExam:
    id: uuid.UUID
    start_time: object
    ended_at: object | None
    status: str
    present_count: int
    absent_count: int
    flagged_count: int


@dataclass
class PastSession:
    id: uuid.UUID
    session_date: date
    start_time: object
    status: str
    absent_count: int
    present_count: int


@dataclass
class CourseHistory:
    course: Course
    semester: Semester
    exams: list[PastExam] = field(default_factory=list)
    sessions: list[PastSession] = field(default_factory=list)


@dataclass
class HistoryIndex:
    """The Semester → Course drill-down of spec §4.7 D, before a course is chosen."""

    semesters: list[Semester] = field(default_factory=list)
    courses_by_semester: dict[uuid.UUID, list[Course]] = field(default_factory=dict)


async def history_index(session: AsyncSession, principal: Principal) -> HistoryIndex:
    """Every semester and course this caller can open a report for."""
    rows = (
        await session.execute(
            select(Semester, Course)
            .join(CourseSection, CourseSection.semester_id == Semester.id)
            .join(Course, Course.id == CourseSection.course_id)
            .where(CourseSection.id.in_(_visible_section_ids(principal)))
            .distinct()
            .order_by(Semester.start_date.desc(), Course.course_code)
        )
    ).all()

    index = HistoryIndex()
    seen: set[uuid.UUID] = set()
    for semester, course in rows:
        if semester.id not in seen:
            seen.add(semester.id)
            index.semesters.append(semester)
            index.courses_by_semester[semester.id] = []
        courses = index.courses_by_semester[semester.id]
        if all(existing.id != course.id for existing in courses):
            courses.append(course)
    return index


async def course_history(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, semester_id: uuid.UUID
) -> CourseHistory:
    """Past exams and past sessions for one course in one semester, each openable in full."""
    course = await _course_in_scope(session, principal, course_id)
    semester = await _semester_in_scope(session, principal, semester_id)
    history = CourseHistory(course=course, semester=semester)

    section_ids = set(
        (
            await session.scalars(
                select(CourseSection.id).where(
                    CourseSection.course_id == course_id,
                    CourseSection.semester_id == semester_id,
                    CourseSection.id.in_(_visible_section_ids(principal)),
                )
            )
        ).all()
    )
    if not section_ids:
        return history

    # `course_section_ids` and `section_ids` are array columns, so the overlap is decided in
    # Python — the same way `exam_service.list_active` scopes exams to what a caller can see.
    # An exam hall holds a handful of sections, so there is nothing here worth a GIN index.
    exams = [
        exam
        for exam in (
            await session.scalars(
                select(ExamSession)
                .where(ExamSession.university_id == principal.university.id)
                .order_by(ExamSession.start_time.desc())
            )
        ).all()
        if section_ids.intersection(exam.course_section_ids)
    ]
    for exam in exams:
        counts = await exam_service.pre_attendance_counts(session, exam)
        flagged = await session.scalar(
            select(func.count(func.distinct(ProctoringEvent.student_id))).where(
                ProctoringEvent.exam_session_id == exam.id,
                ProctoringEvent.student_id.is_not(None),
            )
        )
        history.exams.append(
            PastExam(
                id=exam.id,
                start_time=exam.start_time,
                ended_at=exam.ended_at,
                status=exam.status.value,
                present_count=counts["present"],
                absent_count=counts["absent"],
                flagged_count=int(flagged or 0),
            )
        )

    sessions = [
        attendance
        for attendance in (
            await session.scalars(
                select(AttendanceSession)
                .where(
                    AttendanceSession.course_id == course_id,
                    AttendanceSession.university_id == principal.university.id,
                )
                .order_by(AttendanceSession.start_time.desc())
            )
        ).all()
        if section_ids.intersection(attendance.section_ids)
    ]
    for attendance in sessions:
        marks = (
            await session.execute(
                select(Attendance.status, func.count(Attendance.id))
                .where(
                    Attendance.session_id == attendance.id,
                    Attendance.section_id.in_(_visible_section_ids(principal)),
                )
                .group_by(Attendance.status)
            )
        ).all()
        tally = {status: int(count) for status, count in marks}
        history.sessions.append(
            PastSession(
                id=attendance.id,
                session_date=attendance.session_date,
                start_time=attendance.start_time,
                status=attendance.status.value,
                present_count=tally.get(AttendanceStatus.PRESENT, 0),
                absent_count=tally.get(AttendanceStatus.ABSENT, 0),
            )
        )
    return history
