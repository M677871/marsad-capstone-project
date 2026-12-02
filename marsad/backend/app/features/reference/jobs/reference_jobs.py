import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.reference.enums.sync_enums import SyncStatus
from app.features.reference.services.sync_service import SyncService, active_university_ids

# The name it has always logged under (log filters key on it), not this module path.
logger = logging.getLogger("app.core.reference.periodic_sync")


async def run_periodic_sync(
    sessionmaker: async_sessionmaker[AsyncSession],
    sync_service: SyncService,
    *,
    interval_seconds: float,
    stop: asyncio.Event,
) -> None:
    while not stop.is_set():
        try:
            async with sessionmaker() as session:
                university_ids = await active_university_ids(session)
            for university_id in university_ids:
                if stop.is_set():
                    break
                result = await sync_service.sync(university_id)
                if result.status is SyncStatus.FAILED:
                    logger.warning("Periodic sync failed for %s: %s", university_id, result.error)
        except Exception:
            logger.exception("Periodic SIS sync iteration crashed; will retry next interval")

        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue
