import uuid

from app.features.admin.dto import (
    OnboardResponse,
    UniversityCreateRequest,
    UniversityResponse,
    UniversityUpdateRequest,
)
from app.features.admin.services import onboard_university, university_service
from app.features.reference import Sync
from app.features.sis import SIS
from app.features.sync import SyncResultResponse
from app.shared.dependencies import DBSession
from app.shared.middleware.authenticate import PlatformAdminUser


async def list_universities(
    _admin: PlatformAdminUser, session: DBSession
) -> list[UniversityResponse]:
    universities = await university_service.all_universities(session)
    return [UniversityResponse.model_validate(u) for u in universities]


async def create_university(
    body: UniversityCreateRequest,
    admin: PlatformAdminUser,
    session: DBSession,
    sis_client: SIS,
    sync_service: Sync,
) -> OnboardResponse:
    university, result = await onboard_university(
        session,
        sis_client,
        sync_service,
        sis_university_id=body.sis_university_id,
        timezone=body.timezone,
        admin=admin,
    )
    return OnboardResponse(
        university=UniversityResponse.model_validate(university),
        sync=SyncResultResponse.from_result(result),
    )


async def update_university(
    university_id: uuid.UUID,
    body: UniversityUpdateRequest,
    _admin: PlatformAdminUser,
    session: DBSession,
) -> UniversityResponse:
    university = await university_service.update_university(session, university_id, body)
    return UniversityResponse.model_validate(university)


async def sync_university(
    university_id: uuid.UUID, _admin: PlatformAdminUser, session: DBSession, sync_service: Sync
) -> SyncResultResponse:
    result = await university_service.sync_now(session, sync_service, university_id)
    return SyncResultResponse.from_result(result)
