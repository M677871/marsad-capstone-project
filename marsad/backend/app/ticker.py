"""The background ticker (plan §10 "Background ticker", D-JOB-1).

One asyncio loop in the application lifespan. Its job is the transitions nobody clicks: an
attendance session whose scheduled end time has passed stops accepting frames, so a class that
the instructor forgot to end does not keep recording people walking past the camera.

Two properties this has to hold, both of which come from reading state out of the database
rather than remembering it:

* **safe across restarts** — the loop holds no state of its own, so it picks up where it left
  off after a crash;
* **applied once** — the transition is guarded by the row's own status inside a locked
  transaction, so two ticks (or a tick racing the instructor's End button) cannot double-apply.

For **lectures** it deliberately does not finalize anything: writing absences there is the
instructor's act (D3). For **exams** the spec is explicit that the grace window decides, so
the ticker does settle that register - and then hands the absences to the same section 4.6
machinery and the same notification service everything else uses.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.notifications.channels import Channels
from app.core.realtime.hub import EventHub
from app.features.attendance.jobs import end_overdue_sessions
from app.features.attendance.live_state import LiveSessionRegistry
from app.features.proctoring.jobs import close_due_grace_windows, end_overdue_exams
from app.features.proctoring.live_state import LiveExamRegistry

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
    """Loop until `stop` is set. One slow or failing tick never kills the loop."""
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
            # A database blip must not stop every future tick; the next one retries.
            logger.exception("ticker pass failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue
