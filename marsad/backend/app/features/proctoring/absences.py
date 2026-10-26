"""What happens to a student who misses an exam (spec §4.5 step 5, and §4.6).

Two separate things, both required:

1. **An exam-absence notice**, immediately, to **two recipients on two channels** — the student,
   and *that student's own* instructor. In a combined exam hall spanning several courses, the
   instructor is resolved per student, never "whoever is invigilating".
2. **The §4.6 absence automation**, because spec §4.6 fires on "every single time a student is
   marked absent in a course" and an exam absence is one of those (D-AUTO-2). A student who
   misses an exam moves toward their warning letter and drop prompt like anyone else.

Both reuse what Phase 7 already built. There is deliberately no second notification path here:
the dedupe key, the `sent`/`failed` logging and the "never claim an unsent message was sent"
guarantee all come from `notifications.service`, and a parallel implementation would be a
parallel set of bugs.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import NotificationType, RecipientType
from app.core.notifications import outbox as notifications
from app.core.notifications.templates import exam_absence_instructor, exam_absence_student
from app.core.reference.academic import Course
from app.core.reference.people import Student
from app.features.absence_automation import state_machine as absence_automation
from app.features.proctoring import service as exam_service
from app.features.proctoring.models import ExamPreAttendance, ExamSession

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
        student = await session.get(Student, row.student_id)
        course = await session.get(Course, row.course_id)
        if student is None or course is None:  # pragma: no cover - referential integrity
            continue

        exam_date = _exam_date(exam, exam.start_time)
        # Keyed to this exam and student, so re-closing or retrying can never send it twice.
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

        # The instructor of the student's OWN section (spec §4.5), not the exam's creator.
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

    await session.flush()
    fallout.automation = await run_automation_for(session, exam, absent, now=now)
    # The warning letter §4.6 decided on is queued in the same `pending` state as the notice
    # above, and it is delivered by the same caller. Leaving it out of `queued` would leave a
    # row that says a letter is owed and no one who ever sends it.
    fallout.queued += [item for outcome in fallout.automation for item in outcome.queued]
    return fallout


async def run_automation_for(
    session: AsyncSession,
    exam: ExamSession,
    absent: list[ExamPreAttendance],
    *,
    now: datetime,
) -> list[absence_automation.AutomationOutcome]:
    """Feed each exam absence into the §4.6 state machine (D-AUTO-2).

    `final_absence_count` already counts exam absences alongside lecture ones, so by the time
    this runs the row written a moment ago is part of the total — the same thresholds, warning
    letter and drop prompt apply as for any other absence.
    """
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
    from app.core.reference.academic import CourseSection

    semester_id: uuid.UUID | None = await session.scalar(
        select(CourseSection.semester_id).where(CourseSection.id == section_id)
    )
    return semester_id
