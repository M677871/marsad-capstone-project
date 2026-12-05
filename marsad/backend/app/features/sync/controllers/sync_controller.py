from app.features.reference import Sync
from app.features.sync.dto.sync_dto import SyncResultResponse
from app.features.sync.validators.sync_validators import raise_for_failed_sync
from app.shared.middleware.authorize import DirectorUser


async def sync_my_university(principal: DirectorUser, sync_service: Sync) -> SyncResultResponse:
    result = await sync_service.sync(principal.university.id)
    raise_for_failed_sync(result)
    return SyncResultResponse.from_result(result)
