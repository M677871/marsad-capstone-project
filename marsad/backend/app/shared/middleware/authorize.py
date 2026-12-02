"""Authorization: what the caller may do. Role guards (403) and the university/section scoping
every feature uses (visible_sections is the single scoping query)."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.reference import (
    CourseSection,
    EnrollmentStatus,
    InstructorAssignment,
    SectionEnrollment,
    Student,
)
from app.shared.errors import APIError
from app.shared.middleware.authenticate import Principal, Role, UniversityUser
from app.shared.websocket import RefusedError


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
    return statement.where(CourseSection.id.is_(None))


async def visible_section_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    """The ids of visible_sections: every "which sections may this caller see" set."""
    rows = await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
    return set(rows.all())


async def can_access_section(
    session: AsyncSession, principal: Principal, section_id: uuid.UUID
) -> bool:
    visible = visible_sections(principal).where(CourseSection.id == section_id)
    return bool(await session.scalar(select(visible.exists())))


async def can_view_student(
    session: AsyncSession, principal: Principal, student_id: uuid.UUID
) -> bool:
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


def require_roles(*roles: Role) -> Callable[[Principal], Awaitable[Principal]]:
    async def dependency(principal: UniversityUser) -> Principal:
        if principal.role not in roles:
            raise APIError(403, "forbidden", "Your role does not allow this action")
        return principal

    return dependency


def require_student_self(principal: Principal) -> Student:
    """A student's own record: only a student, and only themselves (403 not_a_student)."""
    if principal.role is not Role.STUDENT or principal.student is None:
        raise APIError(403, "not_a_student", "This view is a student's own record")
    return principal.student


def require_teaching_socket(principal: Principal, message: str) -> None:
    """The socket form of TeachingUser: a socket has no 403, so a student is closed with
    `forbidden` and the socket's own message."""
    if principal.role is Role.STUDENT:
        raise RefusedError("forbidden", message)


DirectorUser = Annotated[Principal, Depends(require_roles(Role.DIRECTOR))]


TeachingUser = Annotated[Principal, Depends(require_roles(Role.INSTRUCTOR, Role.DIRECTOR))]
