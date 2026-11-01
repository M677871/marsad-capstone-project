"""Who a workspace view lists: a scope's roster, and the students of one session."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EnrollmentStatus
from app.core.reference.models.academic import CourseSection, SectionEnrollment
from app.core.reference.models.people import Student
from app.features.attendance import Attendance, AttendanceSession

if TYPE_CHECKING:
    from app.features.reporting.workspace.services.report_filters import ReportScope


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
