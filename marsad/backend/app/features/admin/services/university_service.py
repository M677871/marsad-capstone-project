import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.admin.dto import UniversityUpdateRequest
from app.features.admin.repositories import university_repository
from app.features.admin.validators.university_validators import found_university
from app.features.reference import SyncResult, SyncService, University
from app.features.sync import raise_for_failed_sync


async def all_universities(session: AsyncSession) -> Sequence[University]:
    """Every onboarded university, in onboarding order."""
    return await university_repository.all_in_onboarding_order(session)


async def require_university(session: AsyncSession, university_id: uuid.UUID) -> University:
    return found_university(await university_repository.get(session, university_id))


async def sync_now(
    session: AsyncSession, sync_service: SyncService, university_id: uuid.UUID
) -> SyncResult:
    """Sync one onboarded university now; a failed sync is a 502 carrying the result."""
    await require_university(session, university_id)
    result = await sync_service.sync(university_id)
    raise_for_failed_sync(result)
    return result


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
