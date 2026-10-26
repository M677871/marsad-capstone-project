"""What every report is scoped to, and the one count two reports share.

Moved verbatim from `services/reporting_service.py` when it was split into one module per
report (docs/ARCHITECTURE_REFACTOR.md R6). The rules the reports follow are in `service.py`.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    PreAttendanceStatus,
)
from app.core.errors import APIError
from app.core.identity.access import visible_sections
from app.core.identity.principal import Principal
from app.core.reference.academic import Course, CourseSection, Semester
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.proctoring.models import ExamPreAttendance

# -- scoping ------------------------------------------------------------------------------------


def _visible_section_ids(principal: Principal) -> Select[tuple[uuid.UUID]]:
    """The sections this caller may see, as a subquery for the reports to filter on.

    A director's is their whole university; an instructor's is what they teach. Reports reuse
    exactly this, so "what shows up in a report" can never drift from what the same person can
    already see on the attendance and exam pages.
    """
    return select(visible_sections(principal).subquery().c.id)


async def _course_in_scope(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    """A course the caller teaches (or directs). 404 rather than 403: whether a course exists in
    somebody else's university is not this caller's business to learn."""
    course = await session.get(Course, course_id)
    if course is None or course.university_id != principal.university.id:
        raise APIError(404, "course_not_found", "No such course")
    visible = await session.scalar(
        select(
            select(CourseSection.id)
            .where(
                CourseSection.course_id == course_id,
                CourseSection.id.in_(_visible_section_ids(principal)),
            )
            .exists()
        )
    )
    if not visible:
        raise APIError(404, "course_not_found", "No such course")
    return course


async def _semester_in_scope(
    session: AsyncSession, principal: Principal, semester_id: uuid.UUID
) -> Semester:
    semester = await session.get(Semester, semester_id)
    if semester is None or semester.university_id != principal.university.id:
        raise APIError(404, "semester_not_found", "No such semester")
    return semester


async def _settled_occasions_by_student(
    session: AsyncSession,
    *,
    student_ids: Collection[uuid.UUID],
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
) -> dict[uuid.UUID, int]:
    """How many times each student's attendance was actually decided, in this course.

    The denominator for the percentage, and deliberately the student's **own** settled records
    rather than the number of sessions the course held (D-REP-3). A student who enrolled in
    week five has no record for weeks one to four, and should not be shown as having missed
    them. It counts exactly the rows `final_absence_counts` filters for absences, so the
    numerator and the denominator can never come from different universes.

    One grouped query per source for the whole set of students.
    """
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
            # `pending` means the grace window never closed: that exam decided nothing.
            ExamPreAttendance.status.in_([PreAttendanceStatus.PRESENT, PreAttendanceStatus.ABSENT]),
            CourseSection.semester_id == semester_id,
        )
        .group_by(ExamPreAttendance.student_id)
    )
    for statement in (lectures, exams):
        for student_id, number in (await session.execute(statement)).tuples():
            counts[student_id] += int(number)
    return counts


async def _settled_occasions(
    session: AsyncSession, *, student_id: uuid.UUID, course_id: uuid.UUID, semester_id: uuid.UUID
) -> int:
    """One student's entry of `_settled_occasions_by_student`."""
    counts = await _settled_occasions_by_student(
        session, student_ids=[student_id], course_id=course_id, semester_id=semester_id
    )
    return counts[student_id]
