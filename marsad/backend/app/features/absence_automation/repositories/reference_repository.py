"""The reference rows (course, student, section) absence automation shows beside a prompt."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.reference.models.academic import Course, CourseSection
from app.core.reference.models.people import Student
from app.features.absence_automation.models import DropDecisionPrompt


async def course(session: AsyncSession, course_id: uuid.UUID) -> Course | None:
    return await session.get(Course, course_id)


async def prompt_subjects(
    session: AsyncSession, prompt: DropDecisionPrompt
) -> tuple[Student | None, Course | None, CourseSection | None]:
    """The prompt's student, course and section, looked up one by one (each may be gone)."""
    student = await session.get(Student, prompt.student_id)
    course = await session.get(Course, prompt.course_id)
    section = await session.get(CourseSection, prompt.section_id)
    return student, course, section
