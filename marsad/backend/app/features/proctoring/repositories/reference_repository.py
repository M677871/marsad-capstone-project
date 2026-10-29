"""The reference rows proctoring reads: rosters, sections, courses, instructors, students."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EnrollmentStatus
from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
)
from app.core.reference.models.people import Instructor, Student
from app.features.proctoring.models import ExamSession


async def visible_section_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    return set(
        (
            await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
        ).all()
    )


async def roster(
    session: AsyncSession, exam: ExamSession
) -> Sequence[Row[tuple[uuid.UUID, uuid.UUID, uuid.UUID, str, str, str, str | None]]]:
    """Everyone enrolled in a section the exam covers, with course and contact fields, by name."""
    return (
        await session.execute(
            select(
                SectionEnrollment.student_id,
                SectionEnrollment.section_id,
                CourseSection.course_id,
                Student.name,
                Student.student_number,
                Student.email,
                Student.phone,
            )
            .join(CourseSection, CourseSection.id == SectionEnrollment.section_id)
            .join(Student, Student.id == SectionEnrollment.student_id)
            .where(
                SectionEnrollment.section_id.in_(exam.course_section_ids),
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
            .order_by(Student.name)
        )
    ).all()


async def instructor_for_section(session: AsyncSession, section_id: uuid.UUID) -> Instructor | None:
    found: Instructor | None = await session.scalar(
        select(Instructor)
        .join(InstructorAssignment, InstructorAssignment.instructor_id == Instructor.id)
        .where(InstructorAssignment.section_id == section_id)
        .limit(1)
    )
    return found


async def courses_in(session: AsyncSession, exam: ExamSession) -> list[Course]:
    return list(
        await session.scalars(
            select(Course)
            .join(CourseSection, CourseSection.course_id == Course.id)
            .where(CourseSection.id.in_(exam.course_section_ids))
            .distinct()
        )
    )


async def sections_by_ids(
    session: AsyncSession, section_ids: list[uuid.UUID]
) -> Sequence[CourseSection]:
    return (
        await session.scalars(select(CourseSection).where(CourseSection.id.in_(section_ids)))
    ).all()


async def semester_of(session: AsyncSession, section_id: uuid.UUID) -> uuid.UUID | None:
    semester_id: uuid.UUID | None = await session.scalar(
        select(CourseSection.semester_id).where(CourseSection.id == section_id)
    )
    return semester_id


async def student(session: AsyncSession, student_id: uuid.UUID) -> Student | None:
    return await session.get(Student, student_id)


async def course(session: AsyncSession, course_id: uuid.UUID) -> Course | None:
    return await session.get(Course, course_id)
