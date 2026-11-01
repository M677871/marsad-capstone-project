"""Looking up and updating a university the Platform Admin manages."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.reference.models.tenant import University
from app.features.admin.dto import UniversityUpdateRequest
from app.features.admin.repositories import university_repository


async def require_university(session: AsyncSession, university_id: uuid.UUID) -> University:
    university = await university_repository.get(session, university_id)
    if university is None:
        raise APIError(404, "not_found", "University not found")
    return university


async def update_university(
    session: AsyncSession, university_id: uuid.UUID, body: UniversityUpdateRequest
) -> University:
    university = await require_university(session, university_id)
    if body.timezone is not None:
        university.timezone = body.timezone
    if body.is_active is not None:
        university.is_active = body.is_active
    await session.commit()
    await university_repository.refresh(session, university)
    return university
