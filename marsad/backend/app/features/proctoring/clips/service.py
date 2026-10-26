"""The database side of evidence clips: rows, who may watch, retention, the purge, the access log.

**Who may watch a clip** (enforced here, on the server, for the metadata and the stream alike):

* a **director** of the exam's university;
* an **instructor assigned to the flagged student's own section** in that exam — in a hall shared
  by several sections, another section's instructor sees that a flag exists (they may be the
  invigilator) but not the video of somebody else's student;
* for a flag tied to no student (an unattributed detection, a whole-camera flag), an instructor
  of any of the exam's sections;
* **never a student.** Proctoring evidence is not shown to the people in it (spec §4.5 gives
  students no access to proctoring at all); the route guard refuses them before this runs.

Another university's exam is not found at all (404), the same as everywhere else.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ClipScope, ClipStatus, ProctoringReviewStatus, Role
from app.core.errors import APIError
from app.core.identity.access import visible_sections
from app.core.identity.principal import Principal
from app.core.reference.academic import CourseSection
from app.features.proctoring import service as exam_service
from app.features.proctoring.clips.models import ProctoringClip, ProctoringClipAccess
from app.features.proctoring.clips.ports import ClipError, ClipStorage, EncodedClip
from app.features.proctoring.clips.recorder import ClipJob, Recording
from app.features.proctoring.clips.streaming import ByteRange
from app.features.proctoring.clips.window import Retention, marker_seconds, purge_after
from app.features.proctoring.models import ExamPreAttendance, ExamSession, ProctoringEvent

logger = logging.getLogger("app.proctoring.clips")

RESTARTED = (
    "The API restarted before this clip was finished. Recordings are held in memory until "
    "they are encoded, so this moment was not kept."
)
STOPPED = "The API was stopped before this clip was finished, so this moment was not kept."


# -- creating and finishing ----------------------------------------------------------------------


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
    """The row an event gets the moment its clip starts recording: status `processing`.

    The event has only just been created, so it is unreviewed by definition — and its review
    columns are deliberately not read here: on a freshly flushed row they may not be loaded.
    """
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
    rows = list(
        await session.scalars(
            select(ProctoringClip)
            .where(
                ProctoringClip.recording_id == job.recording_id,
                ProctoringClip.status == ClipStatus.PROCESSING,
            )
            .with_for_update()
        )
    )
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
        # A clip that ended early is still evidence, but the reviewer must be told.
        row.note = job.note
    await session.flush()
    return rows


async def fail(session: AsyncSession, recording_id: uuid.UUID, reason: str) -> list[ProctoringClip]:
    rows = list(
        await session.scalars(
            select(ProctoringClip)
            .where(
                ProctoringClip.recording_id == recording_id,
                ProctoringClip.status == ClipStatus.PROCESSING,
            )
            .with_for_update()
        )
    )
    for row in rows:
        row.status = ClipStatus.FAILED
        row.failure_reason = reason[:500]
    await session.flush()
    return rows


async def fail_abandoned(
    session: AsyncSession,
    recording_ids: Sequence[uuid.UUID] | None = None,
    *,
    reason: str = RESTARTED,
) -> int:
    """Rows left `processing` that nothing will ever finish: at startup (all), at shutdown (the
    recordings still open or queued). Saying "failed" is the honest state; "processing" would
    wait for ever."""
    statement = select(ProctoringClip).where(ProctoringClip.status == ClipStatus.PROCESSING)
    if recording_ids is not None:
        if not recording_ids:
            return 0
        statement = statement.where(ProctoringClip.recording_id.in_(list(recording_ids)))
    rows = list(await session.scalars(statement.with_for_update(skip_locked=True)))
    for row in rows:
        row.status = ClipStatus.FAILED
        row.failure_reason = reason
    await session.flush()
    return len(rows)


# -- retention -----------------------------------------------------------------------------------


async def apply_review(
    session: AsyncSession, event: ProctoringEvent, retention: Retention
) -> ProctoringClip | None:
    """A person just confirmed or dismissed the event: its evidence is kept accordingly."""
    clip = await session.scalar(select(ProctoringClip).where(ProctoringClip.event_id == event.id))
    if clip is None or clip.status is ClipStatus.EXPIRED:
        return clip
    clip.purge_after = purge_after(
        event.review_status,
        recorded_at=event.timestamp,
        reviewed_at=event.reviewed_at,
        retention=retention,
    )
    await session.flush()
    return clip


@dataclass(frozen=True)
class PurgeResult:
    clips: int
    files: int
    #: Files that could not be deleted this time (e.g. open elsewhere); retried next run.
    deferred: int


async def purge_due(session: AsyncSession, storage: ClipStorage, *, now: datetime) -> PurgeResult:
    """Delete the evidence whose retention has run out, then record that it is gone.

    A file shared by several events is deleted only when none of them still needs it. The file
    goes first and the rows second: if deleting fails, the rows stay `ready` and the next run
    tries again, so nothing is ever marked deleted while the video still exists.
    """
    due = list(
        await session.scalars(
            select(ProctoringClip)
            .where(ProctoringClip.status == ClipStatus.READY, ProctoringClip.purge_after <= now)
            .with_for_update(skip_locked=True)
        )
    )
    if not due:
        return PurgeResult(clips=0, files=0, deferred=0)
    keys = {row.storage_key for row in due if row.storage_key is not None}
    still_needed = set(
        await session.scalars(
            select(ProctoringClip.storage_key).where(
                ProctoringClip.storage_key.in_(keys),
                ProctoringClip.status == ClipStatus.READY,
                ProctoringClip.purge_after > now,
            )
        )
    )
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
    await session.flush()
    if failed:
        logger.warning(
            "clip purge: %d file(s) could not be deleted and will be retried", len(failed)
        )
    return PurgeResult(clips=expired, files=len(deleted), deferred=len(failed))


# -- who may watch ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class ClipView:
    clip: ProctoringClip
    can_watch: bool


async def _my_section_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    return set(
        (
            await session.scalars(visible_sections(principal).with_only_columns(CourseSection.id))
        ).all()
    )


async def _sections_of(
    session: AsyncSession, exam: ExamSession, student_ids: set[uuid.UUID]
) -> dict[uuid.UUID, uuid.UUID]:
    if not student_ids:
        return {}
    rows = await session.execute(
        select(ExamPreAttendance.student_id, ExamPreAttendance.section_id).where(
            ExamPreAttendance.exam_session_id == exam.id,
            ExamPreAttendance.student_id.in_(student_ids),
        )
    )
    return {student_id: section_id for student_id, section_id in rows.tuples()}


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
    mine = await _my_section_ids(session, principal) if principal.role is Role.INSTRUCTOR else set()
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
        for clip in await session.scalars(
            select(ProctoringClip).where(ProctoringClip.event_id.in_([e.id for e in events]))
        )
    }
    if not clips:
        return {}
    mine = await _my_section_ids(session, principal) if principal.role is Role.INSTRUCTOR else set()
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
    exam = await exam_service.load_for(session, principal, exam_id)  # 404 across universities
    event = await session.scalar(
        select(ProctoringEvent).where(
            ProctoringEvent.id == event_id, ProctoringEvent.exam_session_id == exam.id
        )
    )
    if event is None:
        raise APIError(404, "event_not_found", "No such proctoring event in this exam")
    if not await can_watch(session, principal, exam, event):
        raise APIError(
            403,
            "clip_not_yours",
            "Only this student's own instructor and the university's directors can watch this "
            "clip.",
        )
    clip = await session.scalar(select(ProctoringClip).where(ProctoringClip.event_id == event.id))
    if clip is None:
        raise APIError(404, "clip_not_found", "No clip was recorded for this flag.")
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
    session.add(
        ProctoringClipAccess(
            clip_id=clip.id,
            accessed_by=principal.sis_user_id,
            accessed_by_role=principal.role,
            accessed_at=now,
            byte_start=served.start,
            byte_end=served.end,
        )
    )
    await session.flush()
