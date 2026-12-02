"""The SIS mirror as the sync reads and writes it: one university's rows of each kind."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.reference.models.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
    SectionSchedule,
    Semester,
)
from app.features.reference.models.people import Instructor, Student
from app.features.reference.models.tenant import University
from app.shared.database import Base


async def get_university(session: AsyncSession, university_id: uuid.UUID) -> University | None:
    return await session.get(University, university_id)


async def lock_university(session: AsyncSession, university_id: uuid.UUID) -> University | None:
    """The university row, locked FOR UPDATE until the sync commits."""
    locked: University | None = await session.scalar(
        select(University).where(University.id == university_id).with_for_update()
    )
    return locked


async def active_university_ids(session: AsyncSession) -> list[uuid.UUID]:
    return list(await session.scalars(select(University.id).where(University.is_active)))


async def semesters_of(session: AsyncSession, university_id: uuid.UUID) -> Sequence[Semester]:
    return (
        await session.scalars(select(Semester).where(Semester.university_id == university_id))
    ).all()


async def students_of(session: AsyncSession, university_id: uuid.UUID) -> Sequence[Student]:
    return (
        await session.scalars(select(Student).where(Student.university_id == university_id))
    ).all()


async def instructors_of(session: AsyncSession, university_id: uuid.UUID) -> Sequence[Instructor]:
    return (
        await session.scalars(select(Instructor).where(Instructor.university_id == university_id))
    ).all()


async def courses_of(session: AsyncSession, university_id: uuid.UUID) -> Sequence[Course]:
    return (
        await session.scalars(select(Course).where(Course.university_id == university_id))
    ).all()


async def sections_of(session: AsyncSession, university_id: uuid.UUID) -> Sequence[CourseSection]:
    return (
        await session.scalars(
            select(CourseSection).where(CourseSection.university_id == university_id)
        )
    ).all()


async def schedules_of(
    session: AsyncSession, university_id: uuid.UUID
) -> Sequence[SectionSchedule]:
    return (
        await session.scalars(
            select(SectionSchedule)
            .join(CourseSection, SectionSchedule.section_id == CourseSection.id)
            .where(CourseSection.university_id == university_id)
        )
    ).all()


async def assignments_of(
    session: AsyncSession, university_id: uuid.UUID
) -> Sequence[InstructorAssignment]:
    return (
        await session.scalars(
            select(InstructorAssignment)
            .join(Instructor, InstructorAssignment.instructor_id == Instructor.id)
            .where(Instructor.university_id == university_id)
        )
    ).all()


async def enrollments_of(
    session: AsyncSession, university_id: uuid.UUID
) -> Sequence[SectionEnrollment]:
    return (
        await session.scalars(
            select(SectionEnrollment)
            .join(CourseSection, SectionEnrollment.section_id == CourseSection.id)
            .where(CourseSection.university_id == university_id)
        )
    ).all()


def add(session: AsyncSession, row: Base) -> None:
    session.add(row)


async def delete(session: AsyncSession, row: Base) -> None:
    await session.delete(row)


async def flush(session: AsyncSession) -> None:
    await session.flush()
