import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.absence_automation.models import DropDecisionPrompt
from app.features.absence_automation.repositories import (
    drop_prompt_repository,
    reference_repository,
)
from app.features.absence_automation.validators import found_open_prompt
from app.features.reference import Course, CourseSection, Student
from app.shared.middleware.authenticate import Principal


async def require_open_prompt(
    session: AsyncSession, principal: Principal, prompt_id: uuid.UUID
) -> DropDecisionPrompt:
    return found_open_prompt(
        await drop_prompt_repository.visible_by_id(session, principal, prompt_id)
    )


async def open_prompts(session: AsyncSession, principal: Principal) -> list[DropDecisionPrompt]:
    """Prompts waiting on this instructor (or every one in a director's university)."""
    return await drop_prompt_repository.open_for(session, principal)


async def prompt_subjects(
    session: AsyncSession, prompt: DropDecisionPrompt
) -> tuple[Student | None, Course | None, CourseSection | None]:
    """The prompt's student, course and section (each may be gone)."""
    return await reference_repository.prompt_subjects(session, prompt)
