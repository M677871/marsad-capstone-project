from __future__ import annotations

import logging
import uuid
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AttendanceSessionStatus,
    AttendanceStatus,
    DropPromptStatus,
    EnrollmentStatus,
    NotificationType,
    PreAttendanceStatus,
    RecipientType,
)
from app.core.notifications import outbox as notifications
from app.core.notifications.templates import (
    absence_warning_instructor,
    absence_warning_student,
    drop_prompt_text,
)
from app.core.reference.models.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
)
from app.core.reference.models.people import Instructor, Student
from app.features.absence_automation.models import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    DropDecisionPrompt,
)
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.proctoring.models import ExamPreAttendance

logger = logging.getLogger("app.automation")

DEFAULT_WARNING_THRESHOLD = 3
DEFAULT_DROP_THRESHOLD = 6
DEFAULT_RE_ASK_INTERVAL = 1


@dataclass
class AutomationOutcome:
    """What the state machine did for one student, in one course."""

    student_id: uuid.UUID
    course_id: uuid.UUID
    count: int
    warning_sent: bool = False
    prompt_created: DropDecisionPrompt | None = None
    queued: list[notifications.Queued] = field(default_factory=list)


@dataclass(frozen=True)
class Thresholds:
    warning: int
    drop: int
    re_ask: int


async def thresholds_for(session: AsyncSession, course_id: uuid.UUID) -> Thresholds:
    config = await session.scalar(
        select(AbsenceAutomationConfig).where(AbsenceAutomationConfig.course_id == course_id)
    )
    if config is None:
        return Thresholds(
            DEFAULT_WARNING_THRESHOLD, DEFAULT_DROP_THRESHOLD, DEFAULT_RE_ASK_INTERVAL
        )
    return Thresholds(config.warning_threshold, config.drop_threshold, config.re_ask_interval)


async def final_absence_counts(
    session: AsyncSession,
    *,
    student_ids: Collection[uuid.UUID],
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
) -> dict[uuid.UUID, int]:
    """Every final absence for each of these students, in this course, this semester."""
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
            Attendance.status == AttendanceStatus.ABSENT,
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
            ExamPreAttendance.status == PreAttendanceStatus.ABSENT,
            CourseSection.semester_id == semester_id,
        )
        .group_by(ExamPreAttendance.student_id)
    )
    for statement in (lectures, exams):
        for student_id, number in (await session.execute(statement)).tuples():
            counts[student_id] += int(number)
    return counts


async def final_absence_count(
    session: AsyncSession, *, student_id: uuid.UUID, course_id: uuid.UUID, semester_id: uuid.UUID
) -> int:
    """Every final absence for this student, in this course, this semester."""
    counts = await final_absence_counts(
        session, student_ids=[student_id], course_id=course_id, semester_id=semester_id
    )
    return counts[student_id]


async def _state_row(
    session: AsyncSession,
    *,
    student_id: uuid.UUID,
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
    section_id: uuid.UUID,
) -> AbsenceAutomationState:
    existing = await session.scalar(
        select(AbsenceAutomationState)
        .where(
            AbsenceAutomationState.student_id == student_id,
            AbsenceAutomationState.course_id == course_id,
            AbsenceAutomationState.semester_id == semester_id,
        )
        .with_for_update()
    )
    if existing is not None:
        return existing
    created = AbsenceAutomationState(
        student_id=student_id,
        course_id=course_id,
        semester_id=semester_id,
        section_id=section_id,
    )
    session.add(created)
    await session.flush()
    return created


def should_warn(count: int, thresholds: Thresholds, state: AbsenceAutomationState) -> bool:
    """Spec §4.6: once ever, at the warning threshold."""
    return state.warning_sent_at is None and count >= thresholds.warning


def should_prompt(
    count: int,
    thresholds: Thresholds,
    state: AbsenceAutomationState,
    *,
    has_open_prompt: bool,
) -> bool:
    """Spec §4.6: at the drop threshold, and again `re_ask_interval` absences after a "No"."""
    if state.dropped_at is not None or has_open_prompt:
        return False
    if state.count_at_last_no is None:
        return count >= thresholds.drop
    return count - state.count_at_last_no >= thresholds.re_ask


async def _instructor_for(session: AsyncSession, section_id: uuid.UUID) -> Instructor | None:
    found: Instructor | None = await session.scalar(
        select(Instructor)
        .join(InstructorAssignment, InstructorAssignment.instructor_id == Instructor.id)
        .where(InstructorAssignment.section_id == section_id)
        .limit(1)
    )
    return found


async def run_for_absence(
    session: AsyncSession,
    *,
    student_id: uuid.UUID,
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
    section_id: uuid.UUID,
    now: datetime,
) -> AutomationOutcome:
    """Run the state machine for one absence that has just become final."""
    count = await final_absence_count(
        session, student_id=student_id, course_id=course_id, semester_id=semester_id
    )
    outcome = AutomationOutcome(student_id=student_id, course_id=course_id, count=count)
    if count == 0:
        return outcome

    state = await _state_row(
        session,
        student_id=student_id,
        course_id=course_id,
        semester_id=semester_id,
        section_id=section_id,
    )
    if state.dropped_at is not None:
        return outcome

    thresholds = await thresholds_for(session, course_id)
    student = await session.get(Student, student_id)
    course = await session.get(Course, course_id)
    if student is None or course is None:  # pragma: no cover - referential integrity
        return outcome
    instructor = await _instructor_for(session, section_id)

    if should_warn(count, thresholds, state):
        outcome.warning_sent = True
        state.warning_sent_at = now
        scope = f"{student_id}:{course_id}:{semester_id}"
        outcome.queued += await notifications.queue(
            session,
            type_=NotificationType.ABSENCE_WARNING,
            recipient=notifications.Recipient(
                type=RecipientType.STUDENT,
                id=student.id,
                name=student.name,
                email=student.email,
                phone=student.phone,
            ),
            message=absence_warning_student(
                student_name=student.name,
                count=count,
                course_name=course.course_name,
                course_code=course.course_code,
            ),
            scope=scope,
            course_id=course_id,
            student_id=student_id,
        )
        if instructor is not None:
            outcome.queued += await notifications.queue(
                session,
                type_=NotificationType.ABSENCE_WARNING,
                recipient=notifications.Recipient(
                    type=RecipientType.INSTRUCTOR,
                    id=instructor.id,
                    name=instructor.name,
                    email=instructor.email,
                    phone=instructor.phone,
                ),
                message=absence_warning_instructor(
                    student_name=student.name,
                    student_number=student.student_number,
                    count=count,
                    course_name=course.course_name,
                    course_code=course.course_code,
                ),
                scope=scope,
                course_id=course_id,
                student_id=student_id,
            )
        else:
            logger.warning(
                "no instructor assigned to section %s; the warning letter reached the student only",
                section_id,
            )

    open_prompt = await session.scalar(
        select(DropDecisionPrompt).where(
            DropDecisionPrompt.student_id == student_id,
            DropDecisionPrompt.course_id == course_id,
            DropDecisionPrompt.semester_id == semester_id,
            DropDecisionPrompt.status.in_([DropPromptStatus.PENDING, DropPromptStatus.SIS_FAILED]),
        )
    )
    if should_prompt(count, thresholds, state, has_open_prompt=open_prompt is not None):
        prompt = DropDecisionPrompt(
            student_id=student_id,
            course_id=course_id,
            section_id=section_id,
            semester_id=semester_id,
            absence_count=count,
            status=DropPromptStatus.PENDING,
        )
        session.add(prompt)
        await session.flush()
        outcome.prompt_created = prompt

    return outcome


async def run_for_session(
    session: AsyncSession, attendance: AttendanceSession, *, now: datetime
) -> list[AutomationOutcome]:
    """Run the state machine for every absence a just-finalized session created."""
    rows = (
        await session.execute(
            select(Attendance.student_id, Attendance.section_id, CourseSection.semester_id)
            .join(CourseSection, CourseSection.id == Attendance.section_id)
            .where(
                Attendance.session_id == attendance.id,
                Attendance.status == AttendanceStatus.ABSENT,
            )
        )
    ).all()

    outcomes = []
    for student_id, section_id, semester_id in rows:
        outcomes.append(
            await run_for_absence(
                session,
                student_id=student_id,
                course_id=attendance.course_id,
                semester_id=semester_id,
                section_id=section_id,
                now=now,
            )
        )
    return outcomes


async def mark_dropped_locally(
    session: AsyncSession,
    *,
    student_id: uuid.UUID,
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
    section_id: uuid.UUID,
    now: datetime,
) -> None:
    """Applied **only** after the SIS has accepted the drop (spec §4.6 Yes, step 2)."""
    enrollment = await session.scalar(
        select(SectionEnrollment).where(
            SectionEnrollment.section_id == section_id,
            SectionEnrollment.student_id == student_id,
        )
    )
    if enrollment is not None:
        enrollment.status = EnrollmentStatus.DROPPED
        enrollment.dropped_at = now

    state = await _state_row(
        session,
        student_id=student_id,
        course_id=course_id,
        semester_id=semester_id,
        section_id=section_id,
    )
    state.dropped_at = now
    await session.flush()


def prompt_message(student_name: str, count: int, course_name: str) -> str:
    return drop_prompt_text(student_name=student_name, count=count, course_name=course_name)
