"""Every database read the report workspace makes.

ORM only, and each read covers a whole set — a roster, a list of sessions, a list of exams — in
one grouped or joined query, so a page costs the same number of queries for 4 students as for
400. The absence count is not here: it comes from `absence_automation.final_absence_counts`, the
one definition of it (D-REP-2).

Array columns (`section_ids`, `course_section_ids`) are matched in Python after a course- or
university-wide query, the way the history report and `exam_service` already do: a session or an
exam covers a handful of sections, so there is nothing worth a GIN index.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog, NotificationLog
from app.core.enums import (
    AttendanceSessionStatus,
    AttendanceStatus,
    DropPromptStatus,
    EnrollmentStatus,
    PreAttendanceStatus,
    ProctoringReviewStatus,
)
from app.core.reference.academic import CourseSection, SectionEnrollment
from app.core.reference.people import Instructor, Student
from app.features.absence_automation import state_machine as absence_automation
from app.features.absence_automation.models import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    DropDecisionPrompt,
)
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.proctoring.models import ExamPreAttendance, ExamSession, ProctoringEvent
from app.features.reporting.workspace.filters import ReportScope
from app.features.reporting.workspace.rows import Thresholds


@dataclass(frozen=True)
class RosterEntry:
    student: Student
    section: CourseSection
    enrollment_status: EnrollmentStatus
    dropped_at: datetime | None


async def roster(session: AsyncSession, scope: ReportScope) -> list[RosterEntry]:
    """Everyone enrolled in the scope's sections, including students since dropped — the drop is
    part of their record. One entry per student; an enrolled row wins over a dropped one."""
    if not scope.sections:
        return []
    sections = {section.id: section for section in scope.sections}
    rows = (
        await session.execute(
            select(Student, SectionEnrollment)
            .join(SectionEnrollment, SectionEnrollment.student_id == Student.id)
            .where(SectionEnrollment.section_id.in_(sections))
            .order_by(Student.name, Student.student_number)
        )
    ).tuples()
    found: dict[uuid.UUID, RosterEntry] = {}
    for student, enrollment in rows:
        current = found.get(student.id)
        if current is not None and current.enrollment_status is EnrollmentStatus.ENROLLED:
            continue
        found[student.id] = RosterEntry(
            student=student,
            section=sections[enrollment.section_id],
            enrollment_status=enrollment.status,
            dropped_at=enrollment.dropped_at,
        )
    return list(found.values())


async def thresholds(session: AsyncSession, course_id: uuid.UUID) -> Thresholds:
    """The course's thresholds, from the same function §4.6 decides with."""
    values = await absence_automation.thresholds_for(session, course_id)
    configured = await session.scalar(
        select(AbsenceAutomationConfig.id).where(AbsenceAutomationConfig.course_id == course_id)
    )
    return Thresholds(
        warning=values.warning,
        drop=values.drop,
        re_ask=values.re_ask,
        is_default=configured is None,
    )


async def sessions_in_scope(
    session: AsyncSession, scope: ReportScope, *, use_dates: bool = True
) -> list[AttendanceSession]:
    """Attendance sessions of the course covering one of the scope's sections, oldest first."""
    statement = select(AttendanceSession).where(
        AttendanceSession.course_id == scope.course.id,
        AttendanceSession.university_id == scope.course.university_id,
    )
    if use_dates and scope.date_from:
        statement = statement.where(AttendanceSession.session_date >= scope.date_from)
    if use_dates and scope.date_to:
        statement = statement.where(AttendanceSession.session_date <= scope.date_to)
    wanted = set(scope.section_ids)
    found = await session.scalars(statement.order_by(AttendanceSession.start_time))
    return [attendance for attendance in found if wanted.intersection(attendance.section_ids)]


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


async def actor_names(
    session: AsyncSession, university_id: uuid.UUID, sis_user_ids: Iterable[str | None]
) -> dict[str, str]:
    """Names for the SIS user ids that appear in audit columns. Directors have no local row (the
    SIS exposes no director list), so they are absent here and shown by role instead."""
    wanted = {user_id for user_id in sis_user_ids if user_id}
    if not wanted:
        return {}
    rows = await session.execute(
        select(Instructor.sis_user_id, Instructor.name).where(
            Instructor.university_id == university_id, Instructor.sis_user_id.in_(wanted)
        )
    )
    return dict(rows.tuples().all())


# -- per-student figures, for a whole roster at once ---------------------------------------------


async def present_counts(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Present records in finalized sessions of this course this semester."""
    rows = await session.execute(
        select(Attendance.student_id, func.count(Attendance.id))
        .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
        .where(
            Attendance.student_id.in_(student_ids),
            Attendance.status == AttendanceStatus.PRESENT,
            Attendance.section_id.in_(scope.course_section_ids),
            AttendanceSession.course_id == scope.course.id,
            AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
        )
        .group_by(Attendance.student_id)
    )
    return {student_id: int(count) for student_id, count in rows.tuples()}


async def last_seen(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, datetime]:
    """The latest time each student was recorded present: finalized sessions and settled exams
    only, because only final records are reported."""
    lectures = await session.execute(
        select(Attendance.student_id, func.max(Attendance.timestamp))
        .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
        .where(
            Attendance.student_id.in_(student_ids),
            Attendance.status == AttendanceStatus.PRESENT,
            Attendance.section_id.in_(scope.course_section_ids),
            AttendanceSession.course_id == scope.course.id,
            AttendanceSession.status == AttendanceSessionStatus.FINALIZED,
        )
        .group_by(Attendance.student_id)
    )
    exams = await session.execute(
        select(ExamPreAttendance.student_id, func.max(ExamPreAttendance.first_detected_at))
        .where(
            ExamPreAttendance.student_id.in_(student_ids),
            ExamPreAttendance.course_id == scope.course.id,
            ExamPreAttendance.section_id.in_(scope.course_section_ids),
            ExamPreAttendance.status == PreAttendanceStatus.PRESENT,
        )
        .group_by(ExamPreAttendance.student_id)
    )
    latest: dict[uuid.UUID, datetime] = {}
    for student_id, when in [*lectures.tuples(), *exams.tuples()]:
        if when is not None and (student_id not in latest or when > latest[student_id]):
            latest[student_id] = when
    return latest


async def automation_states(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, AbsenceAutomationState]:
    rows = await session.scalars(
        select(AbsenceAutomationState).where(
            AbsenceAutomationState.student_id.in_(student_ids),
            AbsenceAutomationState.course_id == scope.course.id,
            AbsenceAutomationState.semester_id == scope.semester.id,
        )
    )
    return {state.student_id: state for state in rows}


async def drop_prompts(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[DropDecisionPrompt]]:
    """Every drop prompt per student, oldest first."""
    rows = await session.scalars(
        select(DropDecisionPrompt)
        .where(
            DropDecisionPrompt.student_id.in_(student_ids),
            DropDecisionPrompt.course_id == scope.course.id,
            DropDecisionPrompt.semester_id == scope.semester.id,
        )
        .order_by(DropDecisionPrompt.created_at)
    )
    grouped: dict[uuid.UUID, list[DropDecisionPrompt]] = defaultdict(list)
    for prompt in rows:
        grouped[prompt.student_id].append(prompt)
    return grouped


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


# -- sessions and their records ----------------------------------------------------------------


async def attendance_records(
    session: AsyncSession,
    session_ids: Collection[uuid.UUID],
    student_ids: Collection[uuid.UUID],
) -> dict[tuple[uuid.UUID, uuid.UUID], Attendance]:
    """The records for these students in these sessions, keyed (student, session)."""
    if not session_ids or not student_ids:
        return {}
    rows = await session.scalars(
        select(Attendance).where(
            Attendance.session_id.in_(session_ids), Attendance.student_id.in_(student_ids)
        )
    )
    return {(record.student_id, record.session_id): record for record in rows}


async def session_tallies(
    session: AsyncSession, session_ids: Collection[uuid.UUID], section_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, dict[AttendanceStatus, int]]:
    """Present and absent records per session, counting only the given sections' students."""
    if not session_ids:
        return {}
    rows = await session.execute(
        select(Attendance.session_id, Attendance.status, func.count(Attendance.id))
        .where(Attendance.session_id.in_(session_ids), Attendance.section_id.in_(section_ids))
        .group_by(Attendance.session_id, Attendance.status)
    )
    tallies: dict[uuid.UUID, dict[AttendanceStatus, int]] = defaultdict(dict)
    for session_id, status, count in rows.tuples():
        tallies[session_id][status] = int(count)
    return tallies


async def session_roster(
    session: AsyncSession, attendance: AttendanceSession, section_ids: Collection[uuid.UUID]
) -> list[tuple[Student, CourseSection]]:
    """Students of this session's sections that the caller can see, plus anyone with a record in
    it (a student dropped later keeps the record they had), by name."""
    sections = list(set(attendance.section_ids).intersection(section_ids))
    if not sections:
        return []
    enrolled = (
        await session.execute(
            select(Student, CourseSection)
            .join(SectionEnrollment, SectionEnrollment.student_id == Student.id)
            .join(CourseSection, CourseSection.id == SectionEnrollment.section_id)
            .where(SectionEnrollment.section_id.in_(sections))
        )
    ).tuples()
    recorded = (
        await session.execute(
            select(Student, CourseSection)
            .join(Attendance, Attendance.student_id == Student.id)
            .join(CourseSection, CourseSection.id == Attendance.section_id)
            .where(Attendance.session_id == attendance.id, Attendance.section_id.in_(sections))
        )
    ).tuples()
    found: dict[uuid.UUID, tuple[Student, CourseSection]] = {}
    for student, section in [*recorded, *enrolled]:
        found.setdefault(student.id, (student, section))
    return sorted(found.values(), key=lambda pair: (pair[0].name, pair[0].student_number))


# -- exams --------------------------------------------------------------------------------------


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


async def prompt_tallies(session: AsyncSession, scope: ReportScope) -> dict[DropPromptStatus, int]:
    if not scope.sections:
        return {}
    rows = await session.execute(
        select(DropDecisionPrompt.status, func.count(DropDecisionPrompt.id))
        .where(
            DropDecisionPrompt.course_id == scope.course.id,
            DropDecisionPrompt.semester_id == scope.semester.id,
            DropDecisionPrompt.section_id.in_(scope.section_ids),
        )
        .group_by(DropDecisionPrompt.status)
    )
    return {status: int(count) for status, count in rows.tuples()}


# -- one student's history -----------------------------------------------------------------------


async def notifications_for(
    session: AsyncSession, scope: ReportScope, student_id: uuid.UUID
) -> list[NotificationLog]:
    """Every notice about this student in this course this semester — theirs and the copy their
    instructor received — newest last, failures included."""
    start, end = scope.semester_window
    rows = await session.scalars(
        select(NotificationLog)
        .where(
            NotificationLog.related_student_id == student_id,
            NotificationLog.related_course_id == scope.course.id,
            NotificationLog.created_at >= start,
            NotificationLog.created_at < end,
        )
        .order_by(NotificationLog.created_at)
    )
    return list(rows.all())


async def overrides_for(
    session: AsyncSession,
    student_id: uuid.UUID,
    *,
    session_ids: Collection[uuid.UUID],
    prompt_ids: Collection[uuid.UUID],
) -> list[ManualOverrideLog]:
    """Manual actions about this student in this course: attendance overrides in its sessions,
    and drop decisions on its prompts, oldest first."""
    rows = await session.scalars(
        select(ManualOverrideLog)
        .where(ManualOverrideLog.details["student_id"].as_string() == str(student_id))
        .order_by(ManualOverrideLog.timestamp)
    )
    sessions = {str(session_id) for session_id in session_ids}
    prompts = {str(prompt_id) for prompt_id in prompt_ids}
    return [
        entry
        for entry in rows
        if entry.target_record_id in prompts or entry.details.get("session_id") in sessions
    ]
