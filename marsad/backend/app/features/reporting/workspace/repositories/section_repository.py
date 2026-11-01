"""The sections a workspace view covers: the course's, and the caller's visible ones."""

from __future__ import annotations

import uuid

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course, CourseSection, Semester
from app.features.reporting.repositories.scope_repository import visible_section_ids


def _in_course(course: Course, semester: Semester) -> Select[tuple[CourseSection]]:
    return select(CourseSection).where(
        CourseSection.course_id == course.id, CourseSection.semester_id == semester.id
    )


async def course_section_ids(
    session: AsyncSession, course: Course, semester: Semester
) -> set[uuid.UUID]:
    """Every section of the course in the semester, visible to the caller or not."""
    return set(
        (
            await session.scalars(_in_course(course, semester).with_only_columns(CourseSection.id))
        ).all()
    )


async def visible_course_sections(
    session: AsyncSession, principal: Principal, course: Course, semester: Semester
) -> list[CourseSection]:
    """The caller's visible sections of the course in the semester, by name."""
    return list(
        (
            await session.scalars(
                _in_course(course, semester)
                .where(CourseSection.id.in_(visible_section_ids(principal)))
                .order_by(CourseSection.section_name)
            )
        ).all()
    )


async def visible_section_id_set(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    """Every section the caller may see, in any course."""
    return set((await session.scalars(visible_section_ids(principal))).all())
