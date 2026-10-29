"""Reading drop decision prompts, scoped to the sections the caller can see."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DropPromptStatus
from app.core.identity.services.access import visible_sections
from app.core.identity.services.principal import Principal
from app.features.absence_automation.models import DropDecisionPrompt


async def open_for(session: AsyncSession, principal: Principal) -> list[DropDecisionPrompt]:
    """Prompts waiting on this instructor (or every one in a director's university)."""
    visible = select(visible_sections(principal).subquery().c.id)
    statement = (
        select(DropDecisionPrompt)
        .where(
            DropDecisionPrompt.section_id.in_(visible),
            DropDecisionPrompt.status.in_([DropPromptStatus.PENDING, DropPromptStatus.SIS_FAILED]),
        )
        .order_by(DropDecisionPrompt.created_at)
    )
    return list((await session.scalars(statement)).all())


async def visible_by_id(
    session: AsyncSession, principal: Principal, prompt_id: uuid.UUID
) -> DropDecisionPrompt | None:
    visible = select(visible_sections(principal).subquery().c.id)
    prompt: DropDecisionPrompt | None = await session.scalar(
        select(DropDecisionPrompt).where(
            DropDecisionPrompt.id == prompt_id, DropDecisionPrompt.section_id.in_(visible)
        )
    )
    return prompt
