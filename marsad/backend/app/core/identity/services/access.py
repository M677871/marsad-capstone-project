"""Role-based data scoping (spec §4.1): directors see their whole university, instructors only
their assigned sections, students only sections they are enrolled in."""

import uuid

from sqlalchemy import Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EnrollmentStatus, Role
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import (
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
)
from app.core.reference.models.people import Student


def visible_sections(principal: Principal) -> Select[tuple[CourseSection]]:
    statement = select(CourseSection).where(CourseSection.university_id == principal.university.id)
    if principal.role is Role.DIRECTOR:
        return statement
    if principal.role is Role.INSTRUCTOR and principal.instructor is not None:
        return statement.join(
            InstructorAssignment,
            and_(
                InstructorAssignment.section_id == CourseSection.id,
                InstructorAssignment.instructor_id == principal.instructor.id,
            ),
        )
    if principal.role is Role.STUDENT and principal.student is not None:
        return statement.join(
            SectionEnrollment,
            and_(
                SectionEnrollment.section_id == CourseSection.id,
                SectionEnrollment.student_id == principal.student.id,
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            ),
        )
    # A principal without the profile its role requires can see nothing.
    return statement.where(CourseSection.id.is_(None))


async def can_access_section(
    session: AsyncSession, principal: Principal, section_id: uuid.UUID
) -> bool:
    visible = visible_sections(principal).where(CourseSection.id == section_id)
    return bool(await session.scalar(select(visible.exists())))


async def can_view_student(
    session: AsyncSession, principal: Principal, student_id: uuid.UUID
) -> bool:
    """Whether this principal may already see this student, by the same rules as the sections:
    a director anyone in their university, an instructor anyone enrolled in one of their
    sections, a student only themselves. Used before naming one student to a user in a message
    about another (the enrollment duplicate check)."""
    if principal.role is Role.STUDENT:
        return principal.student is not None and principal.student.id == student_id
    statement = select(Student.id).where(
        Student.id == student_id, Student.university_id == principal.university.id
    )
    if principal.role is not Role.DIRECTOR:
        sections = visible_sections(principal).with_only_columns(CourseSection.id)
        statement = statement.where(
            select(SectionEnrollment.id)
            .where(
                SectionEnrollment.student_id == Student.id,
                SectionEnrollment.section_id.in_(sections),
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
            .exists()
        )
    return bool(await session.scalar(select(statement.exists())))
