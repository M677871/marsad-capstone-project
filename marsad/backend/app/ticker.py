from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.notifications.channels import Channels
from app.core.realtime.hub import EventHub
from app.features.attendance import LiveSessionRegistry, end_overdue_sessions
from app.features.proctoring import LiveExamRegistry, close_due_grace_windows, end_overdue_exams

logger = logging.getLogger("app.ticker")

DEFAULT_INTERVAL_SECONDS = 15.0


async def run_ticker(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    hub: EventHub,
    registry: LiveSessionRegistry,
    exams: LiveExamRegistry,
    channels: Channels,
    interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
    stop: asyncio.Event,
) -> None:
    """Loop until `stop` is set."""
    while not stop.is_set():
        try:
            now = datetime.now(UTC)
            async with sessionmaker() as session:
                await end_overdue_sessions(session, hub=hub, registry=registry, now=now)
                await close_due_grace_windows(
                    session, hub=hub, channels=channels, sessionmaker=sessionmaker, now=now
                )
                await end_overdue_exams(session, hub=hub, exams=exams, now=now)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("ticker pass failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue
