"""Director-triggered "Sync now" for their own university."""

from app.core.dependencies import DirectorUser, Sync
from app.core.dto import SyncResultResponse, raise_for_failed_sync


async def sync_my_university(principal: DirectorUser, sync_service: Sync) -> SyncResultResponse:
    result = await sync_service.sync(principal.university.id)
    raise_for_failed_sync(result)
    return SyncResultResponse.from_result(result)
