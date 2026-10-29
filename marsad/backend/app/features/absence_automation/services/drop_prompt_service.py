"""Finding the drop prompt an instructor answers (spec §4.6)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DropPromptStatus
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.absence_automation.models import DropDecisionPrompt
from app.features.absence_automation.repositories import drop_prompt_repository


async def require_open_prompt(
    session: AsyncSession, principal: Principal, prompt_id: uuid.UUID
) -> DropDecisionPrompt:
    prompt = await drop_prompt_repository.visible_by_id(session, principal, prompt_id)
    if prompt is None:
        raise APIError(404, "prompt_not_found", "No such drop decision prompt")
    if prompt.status in (DropPromptStatus.YES, DropPromptStatus.NO):
        raise APIError(409, "already_decided", "That prompt has already been answered")
    return prompt
