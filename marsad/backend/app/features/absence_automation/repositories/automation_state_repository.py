"""The state machine's reads and writes: final absences, the per-student state row, the open
prompt, the section's instructor, and the enrollment a drop changes."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.absence_automation.enums.automation_enums import DropPromptStatus
from app.features.absence_automation.models import AbsenceAutomationState, DropDecisionPrompt
from app.features.attendance import AttendanceSessionStatus, AttendanceStatus
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.proctoring import PreAttendanceStatus
from app.features.proctoring.models import ExamPreAttendance
from app.features.reference import (
    CourseSection,
    Instructor,
    InstructorAssignment,
    SectionEnrollment,
)


async def final_absence_rows(
    session: AsyncSession,
    *,
    student_ids: list[uuid.UUID],
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
) -> list[tuple[uuid.UUID, int]]:
    """(student, number) of final lecture absences, then of exam absences: two grouped queries."""
    lectures = (
        select(Attendance.student_id, func.count(Attendance.id))
        .join(AttendanceSession, AttendanceSession.id == Attendance.session_id)
        .join(CourseSection, CourseSection.id == Attendance.section_id)
        .where(
            Attendance.student_id.in_(student_ids),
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
            ExamPreAttendance.student_id.in_(student_ids),
            ExamPreAttendance.course_id == course_id,
            ExamPreAttendance.status == PreAttendanceStatus.ABSENT,
            CourseSection.semester_id == semester_id,
        )
        .group_by(ExamPreAttendance.student_id)
    )
    rows: list[tuple[uuid.UUID, int]] = []
    for statement in (lectures, exams):
        for student_id, number in (await session.execute(statement)).tuples():
            rows.append((student_id, int(number)))
    return rows


async def locked_state(
    session: AsyncSession,
    *,
    student_id: uuid.UUID,
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
) -> AbsenceAutomationState | None:
    """The state row, locked FOR UPDATE for the rest of the transaction."""
    existing: AbsenceAutomationState | None = await session.scalar(
        select(AbsenceAutomationState)
        .where(
            AbsenceAutomationState.student_id == student_id,
            AbsenceAutomationState.course_id == course_id,
            AbsenceAutomationState.semester_id == semester_id,
        )
        .with_for_update()
    )
    return existing


async def state(
    session: AsyncSession,
    *,
    student_id: uuid.UUID,
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
) -> AbsenceAutomationState | None:
    found: AbsenceAutomationState | None = await session.scalar(
        select(AbsenceAutomationState).where(
            AbsenceAutomationState.student_id == student_id,
            AbsenceAutomationState.course_id == course_id,
            AbsenceAutomationState.semester_id == semester_id,
        )
    )
    return found


async def instructor_for_section(session: AsyncSession, section_id: uuid.UUID) -> Instructor | None:
    found: Instructor | None = await session.scalar(
        select(Instructor)
        .join(InstructorAssignment, InstructorAssignment.instructor_id == Instructor.id)
        .where(InstructorAssignment.section_id == section_id)
        .limit(1)
    )
    return found


async def open_prompt(
    session: AsyncSession,
    *,
    student_id: uuid.UUID,
    course_id: uuid.UUID,
    semester_id: uuid.UUID,
) -> DropDecisionPrompt | None:
    """A prompt still waiting on a decision (pending, or its SIS drop failed)."""
    found: DropDecisionPrompt | None = await session.scalar(
        select(DropDecisionPrompt).where(
            DropDecisionPrompt.student_id == student_id,
            DropDecisionPrompt.course_id == course_id,
            DropDecisionPrompt.semester_id == semester_id,
            DropDecisionPrompt.status.in_([DropPromptStatus.PENDING, DropPromptStatus.SIS_FAILED]),
        )
    )
    return found


async def absences_in_session(
    session: AsyncSession, attendance_id: uuid.UUID
) -> Sequence[Row[tuple[uuid.UUID, uuid.UUID, uuid.UUID]]]:
    """(student, section, semester) of every absence one session recorded."""
    return (
        await session.execute(
            select(Attendance.student_id, Attendance.section_id, CourseSection.semester_id)
            .join(CourseSection, CourseSection.id == Attendance.section_id)
            .where(
                Attendance.session_id == attendance_id,
                Attendance.status == AttendanceStatus.ABSENT,
            )
        )
    ).all()


async def enrollment(
    session: AsyncSession, *, section_id: uuid.UUID, student_id: uuid.UUID
) -> SectionEnrollment | None:
    found: SectionEnrollment | None = await session.scalar(
        select(SectionEnrollment).where(
            SectionEnrollment.section_id == section_id,
            SectionEnrollment.student_id == student_id,
        )
    )
    return found


def add(session: AsyncSession, row: AbsenceAutomationState | DropDecisionPrompt) -> None:
    session.add(row)


async def flush(session: AsyncSession) -> None:
    await session.flush()
