"""Background task: re-syncs every active university from the SIS on a fixed interval."""

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import SyncStatus
from app.core.reference.sync import SyncService
from app.core.reference.tenant import University

logger = logging.getLogger(__name__)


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
                university_ids = list(
                    await session.scalars(select(University.id).where(University.is_active))
                )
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
