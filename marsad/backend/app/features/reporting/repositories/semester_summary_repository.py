from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.reference import CourseSection, EnrollmentStatus, SectionEnrollment, Student
from app.features.reporting.repositories.scope_repository import visible_section_ids
from app.shared.middleware.authenticate import Principal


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
