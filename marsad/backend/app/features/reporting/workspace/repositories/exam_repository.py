"""Exams, their registers and their proctoring events, as the workspace reads them."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import PreAttendanceStatus, ProctoringReviewStatus
from app.core.reference.models.academic import CourseSection
from app.core.reference.models.people import Student
from app.features.proctoring import ExamPreAttendance, ExamSession, ProctoringEvent

if TYPE_CHECKING:
    from app.features.reporting.workspace.services.report_filters import ReportScope


async def exams_in_scope(
    session: AsyncSession, scope: ReportScope, *, use_dates: bool = True, course_wide: bool = False
) -> list[ExamSession]:
    """Exams covering one of the scope's sections (or, `course_wide`, any section of the course
    this semester), oldest first."""
    statement = select(ExamSession).where(ExamSession.university_id == scope.course.university_id)
    if use_dates and scope.starts_at:
        statement = statement.where(ExamSession.start_time >= scope.starts_at)
    if use_dates and scope.ends_before:
        statement = statement.where(ExamSession.start_time < scope.ends_before)
    wanted = scope.course_section_ids if course_wide else set(scope.section_ids)
    found = await session.scalars(statement.order_by(ExamSession.start_time))
    return [exam for exam in found if wanted.intersection(exam.course_section_ids)]


async def exam_tallies(
    session: AsyncSession, exam_ids: Collection[uuid.UUID], section_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, dict[PreAttendanceStatus, int]]:
    if not exam_ids:
        return {}
    rows = await session.execute(
        select(
            ExamPreAttendance.exam_session_id,
            ExamPreAttendance.status,
            func.count(ExamPreAttendance.id),
        )
        .where(
            ExamPreAttendance.exam_session_id.in_(exam_ids),
            ExamPreAttendance.section_id.in_(section_ids),
        )
        .group_by(ExamPreAttendance.exam_session_id, ExamPreAttendance.status)
    )
    tallies: dict[uuid.UUID, dict[PreAttendanceStatus, int]] = defaultdict(dict)
    for exam_id, status, count in rows.tuples():
        tallies[exam_id][status] = int(count)
    return tallies


async def exam_events(
    session: AsyncSession,
    exam_ids: Collection[uuid.UUID],
    *,
    student_ids: Collection[uuid.UUID] | None = None,
    include_unattributed: bool = True,
) -> list[ProctoringEvent]:
    """Events of these exams, oldest first: for the given students (or anyone), plus — unless
    told otherwise — the ones the camera could tie to no seat (D-REP-5)."""
    if not exam_ids:
        return []
    statement = select(ProctoringEvent).where(ProctoringEvent.exam_session_id.in_(exam_ids))
    if student_ids is not None:
        attributed = ProctoringEvent.student_id.in_(student_ids)
        statement = statement.where(
            attributed | ProctoringEvent.student_id.is_(None)
            if include_unattributed
            else attributed
        )
    return list((await session.scalars(statement.order_by(ProctoringEvent.timestamp))).all())


async def exam_results(
    session: AsyncSession, exam: ExamSession, section_ids: Collection[uuid.UUID]
) -> list[tuple[ExamPreAttendance, Student, CourseSection]]:
    """One exam's register, limited to the given sections, by name."""
    rows = await session.execute(
        select(ExamPreAttendance, Student, CourseSection)
        .join(Student, Student.id == ExamPreAttendance.student_id)
        .join(CourseSection, CourseSection.id == ExamPreAttendance.section_id)
        .where(
            ExamPreAttendance.exam_session_id == exam.id,
            ExamPreAttendance.section_id.in_(section_ids),
        )
        .order_by(Student.name, Student.student_number)
    )
    return list(rows.tuples().all())


async def exam_history(
    session: AsyncSession, scope: ReportScope, student_id: uuid.UUID
) -> list[tuple[ExamPreAttendance, ExamSession]]:
    rows = await session.execute(
        select(ExamPreAttendance, ExamSession)
        .join(ExamSession, ExamSession.id == ExamPreAttendance.exam_session_id)
        .where(
            ExamPreAttendance.student_id == student_id,
            ExamPreAttendance.course_id == scope.course.id,
            ExamPreAttendance.section_id.in_(scope.course_section_ids),
        )
        .order_by(ExamSession.start_time)
    )
    return list(rows.tuples().all())


async def exam_absence_counts(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Exams each student missed: settled exam results, a breakdown shown beside the official
    count, never a substitute for it."""
    rows = await session.execute(
        select(ExamPreAttendance.student_id, func.count(ExamPreAttendance.id))
        .where(
            ExamPreAttendance.student_id.in_(student_ids),
            ExamPreAttendance.course_id == scope.course.id,
            ExamPreAttendance.section_id.in_(scope.course_section_ids),
            ExamPreAttendance.status == PreAttendanceStatus.ABSENT,
        )
        .group_by(ExamPreAttendance.student_id)
    )
    return {student_id: int(count) for student_id, count in rows.tuples()}


async def flag_counts(
    session: AsyncSession, exam_ids: Collection[uuid.UUID], student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int]]:
    """Per student: (events flagged for review, of which still unreviewed)."""
    if not exam_ids:
        return {}
    rows = await session.execute(
        select(ProctoringEvent.student_id, ProctoringEvent.review_status, func.count())
        .where(
            ProctoringEvent.exam_session_id.in_(exam_ids),
            ProctoringEvent.student_id.in_(student_ids),
        )
        .group_by(ProctoringEvent.student_id, ProctoringEvent.review_status)
    )
    totals: dict[uuid.UUID, tuple[int, int]] = {}
    for student_id, review, count in rows.tuples():
        if student_id is None:
            continue
        flagged, unreviewed = totals.get(student_id, (0, 0))
        totals[student_id] = (
            flagged + int(count),
            unreviewed + (int(count) if review is ProctoringReviewStatus.UNREVIEWED else 0),
        )
    return totals
