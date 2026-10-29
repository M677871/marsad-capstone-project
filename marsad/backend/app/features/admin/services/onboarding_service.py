"""University (tenant) onboarding by the Platform Admin (spec §4.1.2, decision D-ADMIN-1)."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.identity.models.platform_admin import PlatformAdmin
from app.core.reference.models.tenant import University
from app.core.reference.services.sync import SyncResult, SyncService
from app.core.sis_client import (
    SISContractError,
    SISDirectory,
    SISResponseError,
    SISUnavailableError,
    SISUniversity,
)
from app.features.admin.repositories import university_repository


async def onboard_university(
    session: AsyncSession,
    sis_client: SISDirectory,
    sync_service: SyncService,
    *,
    sis_university_id: str,
    timezone: str,
    admin: PlatformAdmin,
) -> tuple[University, SyncResult]:
    """Registers a university that exists in the SIS, then runs its first sync.

    If the SIS is unreachable the tenant is still created (onboarding must not depend on the SIS
    being up); the failed sync is reported and can be retried.
    """
    existing = await university_repository.by_sis_id(session, sis_university_id)
    if existing is not None:
        raise APIError(409, "already_onboarded", "This university is already onboarded")

    sis_university: SISUniversity | None
    try:
        sis_university = await sis_client.get_university(sis_university_id)
    except SISUnavailableError:
        sis_university = None
    except SISResponseError as error:
        if error.status_code == 404:
            raise APIError(
                422, "sis_university_not_found", "No university with this id exists in the SIS"
            ) from error
        raise APIError(
            502, "sis_error", f"The SIS rejected the request: {error.message}"
        ) from error
    except SISContractError as error:
        raise APIError(502, "sis_contract_error", str(error)) from error

    university = University(
        id=uuid.uuid4(),
        sis_university_id=sis_university_id,
        name=sis_university.name if sis_university else None,
        timezone=timezone,
        onboarded_by=admin.id,
    )
    university_repository.add(session, university)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise APIError(409, "already_onboarded", "This university is already onboarded") from error

    result = await sync_service.sync(university.id)
    await university_repository.refresh(session, university)
    return university, result
