"""Spec §4.7 C: the end-of-semester summary. What it reads is in
`repositories/semester_summary_repository.py`; the rules every report follows are in
`report_service.py`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, Semester
from app.features.absence_automation import state_machine as absence_automation
from app.features.reporting.repositories import scope_repository, semester_summary_repository
from app.features.reporting.services.scope_service import course_in_scope, semester_in_scope

# -- C. the end-of-semester summary (spec §4.7 C) -------------------------------------------------


@dataclass
class SemesterRow:
    student_id: uuid.UUID
    name: str
    student_number: str
    #: From `absence_automation.final_absence_count` — the same number §4.6 acts on (D-REP-2).
    absences: int
    #: Lecture and exam occasions this student actually has a settled record for.
    occasions: int
    #: None when there is nothing to divide by, rather than a misleading 0% or 100%.
    attendance_rate: float | None


@dataclass
class SemesterSummary:
    course: Course
    semester: Semester
    #: Spec §4.7 C: "every student with ≥1 recorded absence". Students with a clean record are
    #: deliberately not listed.
    rows: list[SemesterRow] = field(default_factory=list)
    students_considered: int = 0


async def semester_summary(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, semester_id: uuid.UUID
) -> SemesterSummary:
    """Absence totals for a course across a semester (spec §4.7 C).

    Which students appear is scoped to the sections this caller can see. Each student's *count*
    is the course-wide total, because that is the number §4.6 measured against the thresholds —
    an instructor asking "why did this student get a warning letter?" has to be shown the same
    figure the letter was based on (D-REP-6).
    """
    course = await course_in_scope(session, principal, course_id)
    semester = await semester_in_scope(session, principal, semester_id)
    summary = SemesterSummary(course=course, semester=semester)

    roster = await semester_summary_repository.enrolled_students(
        session, principal, course_id=course_id, semester_id=semester_id
    )
    summary.students_considered = len(roster)
    # The roster's counts in two grouped queries each, rather than two per student.
    absences_by_student = await absence_automation.final_absence_counts(
        session,
        student_ids=[student.id for student in roster],
        course_id=course_id,
        semester_id=semester_id,
    )
    occasions_by_student = await scope_repository.settled_occasions_by_student(
        session,
        student_ids=[student.id for student in roster],
        course_id=course_id,
        semester_id=semester_id,
    )
    for student in roster:
        absences = absences_by_student[student.id]
        if absences == 0:
            continue
        occasions = occasions_by_student[student.id]
        summary.rows.append(
            SemesterRow(
                student_id=student.id,
                name=student.name,
                student_number=student.student_number,
                absences=absences,
                occasions=occasions,
                attendance_rate=(
                    round((occasions - absences) / occasions, 4) if occasions else None
                ),
            )
        )
    return summary
