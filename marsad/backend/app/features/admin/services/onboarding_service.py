import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.admin.models.platform_admin import PlatformAdmin
from app.features.admin.repositories import university_repository
from app.features.admin.validators.university_validators import require_not_onboarded
from app.features.reference import SyncResult, SyncService, University
from app.features.sis import (
    SISContractError,
    SISDirectory,
    SISResponseError,
    SISUnavailableError,
    SISUniversity,
)
from app.shared.errors import APIError


async def onboard_university(
    session: AsyncSession,
    sis_client: SISDirectory,
    sync_service: SyncService,
    *,
    sis_university_id: str,
    timezone: str,
    admin: PlatformAdmin,
) -> tuple[University, SyncResult]:
    """Registers a university that exists in the SIS, then runs its first sync."""
    require_not_onboarded(await university_repository.by_sis_id(session, sis_university_id))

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
