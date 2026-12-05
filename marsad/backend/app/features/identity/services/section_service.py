import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.identity.repositories import section_repository
from app.features.reference import CourseSection
from app.shared.middleware.authenticate import Principal


async def visible_sections(
    session: AsyncSession, principal: Principal, *, semester_id: uuid.UUID | None
) -> list[CourseSection]:
    """Sections visible to the caller, by course code then section name."""
    sections = await section_repository.visible_with_details(
        session, principal, semester_id=semester_id
    )
    return sorted(sections, key=lambda s: (s.course.course_code, s.section_name))
