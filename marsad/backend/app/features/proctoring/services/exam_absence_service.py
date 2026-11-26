from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import NotificationType, RecipientType
from app.core.notifications import outbox as notifications
from app.core.notifications.templates import exam_absence_instructor, exam_absence_student
from app.features.absence_automation import state_machine as absence_automation
from app.features.proctoring.models import ExamPreAttendance, ExamSession
from app.features.proctoring.repositories import exam_repository, reference_repository
from app.features.proctoring.services import exam_service

logger = logging.getLogger("app.exams")


@dataclass
class AbsenceFallout:
    """Everything that followed from the grace window closing."""

    notified: int = 0
    queued: list[notifications.Queued] = field(default_factory=list)
    automation: list[absence_automation.AutomationOutcome] = field(default_factory=list)


def _exam_date(exam: ExamSession, row_date: datetime) -> str:
    return row_date.date().isoformat()


async def handle_absences(
    session: AsyncSession,
    exam: ExamSession,
    absent: list[ExamPreAttendance],
    *,
    now: datetime,
) -> AbsenceFallout:
    """Notify each absent student and their own instructor, then run §4.6 for each absence."""
    fallout = AbsenceFallout()
    if not absent:
        return fallout

    for row in absent:
        student = await reference_repository.student(session, row.student_id)
        course = await reference_repository.course(session, row.course_id)
        if student is None or course is None:  # pragma: no cover - referential integrity
            continue

        exam_date = _exam_date(exam, exam.start_time)
        scope = f"{exam.id}:{student.id}"

        fallout.queued += await notifications.queue(
            session,
            type_=NotificationType.EXAM_ABSENCE,
            recipient=notifications.Recipient(
                type=RecipientType.STUDENT,
                id=student.id,
                name=student.name,
                email=student.email,
                phone=student.phone,
            ),
            message=exam_absence_student(course_name=course.course_name, exam_date=exam_date),
            scope=scope,
            course_id=course.id,
            student_id=student.id,
        )

        instructor = await exam_service.instructor_for_section(session, row.section_id)
        if instructor is None:
            logger.warning(
                "no instructor assigned to section %s; the exam-absence notice reached the "
                "student only",
                row.section_id,
            )
        else:
            fallout.queued += await notifications.queue(
                session,
                type_=NotificationType.EXAM_ABSENCE,
                recipient=notifications.Recipient(
                    type=RecipientType.INSTRUCTOR,
                    id=instructor.id,
                    name=instructor.name,
                    email=instructor.email,
                    phone=instructor.phone,
                ),
                message=exam_absence_instructor(
                    student_name=student.name,
                    student_number=student.student_number,
                    course_name=course.course_name,
                    exam_date=exam_date,
                ),
                scope=scope,
                course_id=course.id,
                student_id=student.id,
            )

        row.notified_at = now
        fallout.notified += 1

    await exam_repository.flush(session)
    fallout.automation = await run_automation_for(session, exam, absent, now=now)
    fallout.queued += [item for outcome in fallout.automation for item in outcome.queued]
    return fallout


async def run_automation_for(
    session: AsyncSession,
    exam: ExamSession,
    absent: list[ExamPreAttendance],
    *,
    now: datetime,
) -> list[absence_automation.AutomationOutcome]:
    """Feed each exam absence into the §4.6 state machine (D-AUTO-2)."""
    outcomes = []
    for row in absent:
        semester_id = await _semester_of(session, row.section_id)
        if semester_id is None:  # pragma: no cover - referential integrity
            continue
        outcomes.append(
            await absence_automation.run_for_absence(
                session,
                student_id=row.student_id,
                course_id=row.course_id,
                semester_id=semester_id,
                section_id=row.section_id,
                now=now,
            )
        )
    return outcomes


async def _semester_of(session: AsyncSession, section_id: uuid.UUID) -> uuid.UUID | None:
    return await reference_repository.semester_of(session, section_id)
