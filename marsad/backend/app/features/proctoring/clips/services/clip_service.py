from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.proctoring.clips.enums.clip_enums import ClipScope, ClipStatus
from app.features.proctoring.clips.models import ProctoringClip, ProctoringClipAccess
from app.features.proctoring.clips.repositories import clip_repository
from app.features.proctoring.clips.services.clip_recorder import ClipJob, Recording
from app.features.proctoring.clips.services.clip_window import (
    Retention,
    marker_seconds,
    purge_after,
)
from app.features.proctoring.clips.services.ports import (
    ClipError,
    ClipMissingError,
    ClipStorage,
    EncodedClip,
)
from app.features.proctoring.clips.validators import found_clip, require_can_watch, streamable
from app.features.proctoring.clips.validators.range_header import (
    ByteRange,
    RangeNotSatisfiableError,
    parse_range,
)
from app.features.proctoring.enums.proctoring_enums import ProctoringReviewStatus
from app.features.proctoring.models import ExamSession, ProctoringEvent
from app.features.proctoring.repositories import (
    event_repository,
    pre_attendance_repository,
)
from app.features.proctoring.services import exam_service
from app.features.proctoring.validators import found_event
from app.shared.errors import APIError
from app.shared.middleware.authenticate import Principal, Role
from app.shared.middleware.authorize import visible_section_ids

logger = logging.getLogger("app.proctoring.clips")

RESTARTED = (
    "The API restarted before this clip was finished. Recordings are held in memory until "
    "they are encoded, so this moment was not kept."
)
STOPPED = "The API was stopped before this clip was finished, so this moment was not kept."


def scope_of(recording: Recording) -> ClipScope:
    """What the clip is meant to show; a crop that proves impossible becomes FULL at finish."""
    return ClipScope.ZONE if recording.zone is not None else ClipScope.FULL


def new_clip_row(
    event: ProctoringEvent,
    *,
    recording_id: uuid.UUID,
    camera_id: str,
    scope: ClipScope,
    retention: Retention,
) -> ProctoringClip:
    """The row an event gets the moment its clip starts recording: status `processing`."""
    return ProctoringClip(
        event_id=event.id,
        exam_session_id=event.exam_session_id,
        recording_id=recording_id,
        camera_id=camera_id,
        scope=scope,
        status=ClipStatus.PROCESSING,
        purge_after=purge_after(
            ProctoringReviewStatus.UNREVIEWED,
            recorded_at=event.timestamp,
            reviewed_at=None,
            retention=retention,
        ),
    )


async def finish(
    session: AsyncSession, job: ClipJob, *, key: str, size: int, encoded: EncodedClip
) -> list[ProctoringClip]:
    """Every row of this recording now points at the one file, each with its own marker."""
    rows = await clip_repository.processing_for_update(session, job.recording_id)
    moments = {moment.event_id: moment for moment in job.moments}
    for row in rows:
        moment = moments.get(row.event_id)
        row.status = ClipStatus.READY
        row.storage_key = key
        row.scope = job.scope
        row.started_at = encoded.started_at
        row.ended_at = encoded.ended_at
        row.duration_seconds = round(encoded.duration_seconds, 3)
        row.size_bytes = size
        row.marker_seconds = (
            marker_seconds(moment.began_at, encoded.started_at, encoded.duration_seconds)
            if moment is not None
            else 0.0
        )
        row.note = job.note
    await clip_repository.flush(session)
    return rows


async def fail(session: AsyncSession, recording_id: uuid.UUID, reason: str) -> list[ProctoringClip]:
    rows = await clip_repository.processing_for_update(session, recording_id)
    for row in rows:
        row.status = ClipStatus.FAILED
        row.failure_reason = reason[:500]
    await clip_repository.flush(session)
    return rows


async def fail_abandoned(
    session: AsyncSession,
    recording_ids: Sequence[uuid.UUID] | None = None,
    *,
    reason: str = RESTARTED,
) -> int:
    if recording_ids is not None and not recording_ids:
        return 0
    rows = await clip_repository.abandoned_for_update(session, recording_ids)
    for row in rows:
        row.status = ClipStatus.FAILED
        row.failure_reason = reason
    await clip_repository.flush(session)
    return len(rows)


async def apply_review(
    session: AsyncSession, event: ProctoringEvent, retention: Retention
) -> ProctoringClip | None:
    """A person just confirmed or dismissed the event: its evidence is kept accordingly."""
    clip = await clip_repository.for_event(session, event.id)
    if clip is None or clip.status is ClipStatus.EXPIRED:
        return clip
    clip.purge_after = purge_after(
        event.review_status,
        recorded_at=event.timestamp,
        reviewed_at=event.reviewed_at,
        retention=retention,
    )
    await clip_repository.flush(session)
    return clip


@dataclass(frozen=True)
class PurgeResult:
    clips: int
    files: int
    deferred: int


async def purge_due(session: AsyncSession, storage: ClipStorage, *, now: datetime) -> PurgeResult:
    """Delete the evidence whose retention has run out, then record that it is gone."""
    due = await clip_repository.due_for_purge(session, now=now)
    if not due:
        return PurgeResult(clips=0, files=0, deferred=0)
    keys = {row.storage_key for row in due if row.storage_key is not None}
    still_needed = await clip_repository.keys_still_needed(session, keys, now=now)
    deleted: set[str] = set()
    failed: set[str] = set()
    for key in keys - still_needed:
        try:
            await asyncio.to_thread(storage.delete, key)
            deleted.add(key)
        except (OSError, ClipError):
            failed.add(key)
    expired = 0
    for row in due:
        if row.storage_key in failed:
            continue
        row.status = ClipStatus.EXPIRED
        row.storage_key = None
        row.purged_at = now
        expired += 1
    await clip_repository.flush(session)
    if failed:
        logger.warning(
            "clip purge: %d file(s) could not be deleted and will be retried", len(failed)
        )
    return PurgeResult(clips=expired, files=len(deleted), deferred=len(failed))


@dataclass(frozen=True)
class ClipView:
    clip: ProctoringClip
    can_watch: bool


async def _sections_of(
    session: AsyncSession, exam: ExamSession, student_ids: set[uuid.UUID]
) -> dict[uuid.UUID, uuid.UUID]:
    if not student_ids:
        return {}
    return await pre_attendance_repository.sections_of_students(session, exam, student_ids)


def _allowed(
    principal: Principal,
    exam: ExamSession,
    event: ProctoringEvent,
    *,
    mine: set[uuid.UUID],
    sections: dict[uuid.UUID, uuid.UUID],
) -> bool:
    if principal.university.id != exam.university_id:
        return False
    if principal.role is Role.DIRECTOR:
        return True
    if principal.role is not Role.INSTRUCTOR:
        return False
    if event.student_id is None:
        return any(section_id in mine for section_id in exam.course_section_ids)
    return sections.get(event.student_id) in mine


async def can_watch(
    session: AsyncSession, principal: Principal, exam: ExamSession, event: ProctoringEvent
) -> bool:
    mine = (
        await visible_section_ids(session, principal)
        if principal.role is Role.INSTRUCTOR
        else set()
    )
    sections = await _sections_of(session, exam, {event.student_id} if event.student_id else set())
    return _allowed(principal, exam, event, mine=mine, sections=sections)


async def views_for(
    session: AsyncSession,
    principal: Principal,
    exam: ExamSession,
    events: Sequence[ProctoringEvent],
) -> dict[uuid.UUID, ClipView]:
    """Each event's clip and whether this caller may watch it — two queries, whatever the count."""
    if not events:
        return {}
    clips = {
        clip.event_id: clip
        for clip in await clip_repository.for_events(session, [e.id for e in events])
    }
    if not clips:
        return {}
    mine = (
        await visible_section_ids(session, principal)
        if principal.role is Role.INSTRUCTOR
        else set()
    )
    sections = await _sections_of(
        session, exam, {e.student_id for e in events if e.student_id is not None}
    )
    return {
        event.id: ClipView(
            clip=clips[event.id],
            can_watch=_allowed(principal, exam, event, mine=mine, sections=sections),
        )
        for event in events
        if event.id in clips
    }


async def load_watchable(
    session: AsyncSession, principal: Principal, exam_id: uuid.UUID, event_id: uuid.UUID
) -> tuple[ExamSession, ProctoringEvent, ProctoringClip]:
    """The exam, event and clip, if this caller may watch it; otherwise the right refusal."""
    exam = await exam_service.load_for(session, principal, exam_id)
    event = found_event(await event_repository.in_exam(session, exam, event_id))
    require_can_watch(await can_watch(session, principal, exam, event))
    clip = found_clip(await clip_repository.for_event(session, event.id))
    return exam, event, clip


async def log_access(
    session: AsyncSession,
    clip: ProctoringClip,
    principal: Principal,
    served: ByteRange,
    *,
    now: datetime,
) -> None:
    """Every request that serves a clip's bytes is recorded: who, when and which bytes."""
    clip_repository.add_access(
        session,
        ProctoringClipAccess(
            clip_id=clip.id,
            accessed_by=principal.sis_user_id,
            accessed_by_role=principal.role,
            accessed_at=now,
            byte_start=served.start,
            byte_end=served.end,
        ),
    )
    await clip_repository.flush(session)


async def review(
    session: AsyncSession,
    principal: Principal,
    exam_id: uuid.UUID,
    *,
    event_id: uuid.UUID,
    review_status: ProctoringReviewStatus,
    retention: Retention,
    now: datetime,
) -> tuple[ExamSession, ProctoringEvent]:
    """Confirm or dismiss an event; its evidence clip is then kept according to the review."""
    exam = await exam_service.load_for(session, principal, exam_id)
    event = await exam_service.review_event(
        session, exam, principal, event_id=event_id, review_status=review_status, now=now
    )
    await apply_review(session, event, retention)
    await session.commit()
    return exam, event


@dataclass(frozen=True)
class ServedClip:
    """The bytes a stream request gets, and what it asked for."""

    chunks: Iterator[bytes]
    size: int
    served: ByteRange
    requested: ByteRange | None


async def open_stream(
    session: AsyncSession,
    principal: Principal,
    exam_id: uuid.UUID,
    event_id: uuid.UUID,
    *,
    storage: ClipStorage,
    range_header: str | None,
    now: datetime,
) -> ServedClip:
    """A clip's bytes for a viewer who may watch it; every served request is logged first."""
    _exam, _event, clip = await load_watchable(session, principal, exam_id, event_id)
    key = streamable(clip)

    try:
        size = await asyncio.to_thread(storage.size, key)
    except ClipMissingError as exc:
        raise APIError(410, "clip_missing", "This clip's video is no longer stored.") from exc
    try:
        requested = parse_range(range_header, size)
    except RangeNotSatisfiableError as exc:
        raise APIError(
            416,
            "range_not_satisfiable",
            "That byte range is outside the clip.",
            headers={"Content-Range": f"bytes */{size}"},
        ) from exc
    served = requested or ByteRange(start=0, end=size - 1)

    await log_access(session, clip, principal, served, now=now)
    await session.commit()

    try:
        chunks = await asyncio.to_thread(storage.read, key, served.start, served.end)
    except ClipMissingError as exc:
        raise APIError(410, "clip_missing", "This clip's video is no longer stored.") from exc
    return ServedClip(chunks=chunks, size=size, served=served, requested=requested)
