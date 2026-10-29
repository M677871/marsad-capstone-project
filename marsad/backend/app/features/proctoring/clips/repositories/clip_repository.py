"""Evidence-clip rows and their access log. The video itself is in clip_file_storage."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ClipStatus
from app.features.proctoring.clips.models import ProctoringClip, ProctoringClipAccess


async def processing_for_update(
    session: AsyncSession, recording_id: uuid.UUID
) -> list[ProctoringClip]:
    """A recording's rows still being processed, row-locked."""
    return list(
        await session.scalars(
            select(ProctoringClip)
            .where(
                ProctoringClip.recording_id == recording_id,
                ProctoringClip.status == ClipStatus.PROCESSING,
            )
            .with_for_update()
        )
    )


async def abandoned_for_update(
    session: AsyncSession, recording_ids: Sequence[uuid.UUID] | None
) -> list[ProctoringClip]:
    """Rows left processing (of these recordings, or all), row-locked, skipping locked ones."""
    statement = select(ProctoringClip).where(ProctoringClip.status == ClipStatus.PROCESSING)
    if recording_ids is not None:
        statement = statement.where(ProctoringClip.recording_id.in_(list(recording_ids)))
    return list(await session.scalars(statement.with_for_update(skip_locked=True)))


async def for_event(session: AsyncSession, event_id: uuid.UUID) -> ProctoringClip | None:
    clip: ProctoringClip | None = await session.scalar(
        select(ProctoringClip).where(ProctoringClip.event_id == event_id)
    )
    return clip


async def for_events(session: AsyncSession, event_ids: list[uuid.UUID]) -> Sequence[ProctoringClip]:
    return (
        await session.scalars(select(ProctoringClip).where(ProctoringClip.event_id.in_(event_ids)))
    ).all()


async def due_for_purge(session: AsyncSession, *, now: datetime) -> list[ProctoringClip]:
    """Ready clips whose retention has run out, row-locked, skipping locked ones."""
    return list(
        await session.scalars(
            select(ProctoringClip)
            .where(ProctoringClip.status == ClipStatus.READY, ProctoringClip.purge_after <= now)
            .with_for_update(skip_locked=True)
        )
    )


async def keys_still_needed(
    session: AsyncSession, keys: set[str], *, now: datetime
) -> set[str | None]:
    """Of these files, the ones another ready clip still needs."""
    return set(
        await session.scalars(
            select(ProctoringClip.storage_key).where(
                ProctoringClip.storage_key.in_(keys),
                ProctoringClip.status == ClipStatus.READY,
                ProctoringClip.purge_after > now,
            )
        )
    )


def add(session: AsyncSession, clip: ProctoringClip) -> None:
    session.add(clip)


def add_access(session: AsyncSession, access: ProctoringClipAccess) -> None:
    session.add(access)


def add_all(session: AsyncSession, rows: Iterable[ProctoringClip]) -> None:
    session.add_all(rows)


async def flush(session: AsyncSession) -> None:
    await session.flush()
