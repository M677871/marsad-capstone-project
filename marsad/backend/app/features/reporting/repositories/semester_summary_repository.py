"""What the end-of-semester summary reads (spec §4.7 C)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EnrollmentStatus
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import CourseSection, SectionEnrollment
from app.core.reference.models.people import Student
from app.features.reporting.repositories.scope_repository import visible_section_ids


async def enrolled_students(
    session: AsyncSession, principal: Principal, *, course_id: uuid.UUID, semester_id: uuid.UUID
) -> list[Student]:
    """The students enrolled in the caller's sections of this course and semester, by name."""
    students = (
        await session.execute(
            select(Student)
            .join(SectionEnrollment, SectionEnrollment.student_id == Student.id)
            .join(CourseSection, CourseSection.id == SectionEnrollment.section_id)
            .where(
                CourseSection.course_id == course_id,
                CourseSection.semester_id == semester_id,
                CourseSection.id.in_(visible_section_ids(principal)),
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
            .distinct()
            .order_by(Student.name)
        )
    ).scalars()
    return list(students)
