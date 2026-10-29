"""The seams the live proctoring pipeline calls. Each one is safe to call with clips switched off.

They are called at exactly four points, all *after* what the pipeline already did:

* `on_frame`        — `_stream_exam` received a frame (before inference, so the frame that
                      confirms an event is already in the buffer when the event opens);
* `on_event_opened` — `_watch_seats` created an event **and has already committed and announced
                      it**. The live alert is never held up by a clip: the clip attaches after;
* `on_event_closed` — the watcher reported a condition over;
* `on_camera_closed`— an exam camera's socket ended.

**A clip can never break proctoring.** Every hook catches its own failures and logs them (with
no student data): a broken clip must cost a clip, never a frame, an event or an alert.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from app.features.proctoring.clips.dependencies.clip_runtime import ClipRuntime
from app.features.proctoring.clips.jobs.clip_worker import publish_clip_state
from app.features.proctoring.clips.repositories import clip_repository
from app.features.proctoring.clips.services import clip_service as service
from app.features.proctoring.clips.services.clip_window import Box
from app.features.proctoring.models import ExamSession, ProctoringEvent

logger = logging.getLogger("app.proctoring.clips")


def on_frame(
    clips: ClipRuntime | None,
    *,
    exam_id: uuid.UUID,
    camera_id: str,
    jpeg: bytes,
    received_at: datetime,
) -> None:
    if clips is None or not clips.enabled:
        return
    try:
        clips.recorder.frame(exam_id, camera_id, jpeg, received_at)
    except Exception:
        logger.exception("evidence clips: buffering a frame failed")


async def on_event_opened(
    clips: ClipRuntime | None,
    *,
    exam: ExamSession,
    event: ProctoringEvent,
    zone: Box | None,
) -> None:
    """Start the clip of an event that has already been stored and announced."""
    if clips is None or not clips.enabled:
        return
    try:
        recording = clips.recorder.event_opened(
            exam_id=exam.id,
            camera_id=event.camera_id,
            event_id=event.id,
            event_type=event.event_type.value,
            student_id=event.student_id,
            began_at=event.timestamp,
            zone=zone,
        )
        row = service.new_clip_row(
            event,
            recording_id=recording.id,
            camera_id=recording.camera_id,
            scope=service.scope_of(recording),
            retention=clips.retention,
        )
        # Its own session: the frame's session belongs to the pipeline, and a failure here must
        # not roll back or expire anything the pipeline holds.
        async with clips.sessionmaker() as session:
            clip_repository.add(session, row)
            await session.commit()
        publish_clip_state(clips.hub, exam, [row])
    except Exception:
        logger.exception("evidence clips: starting a clip failed")


def on_event_closed(
    clips: ClipRuntime | None,
    *,
    exam_id: uuid.UUID,
    student_id: uuid.UUID | None,
    event_type: str,
    cleared_at: datetime,
    now: datetime,
) -> None:
    if clips is None or not clips.enabled:
        return
    try:
        clips.recorder.event_closed(
            exam_id=exam_id,
            student_id=student_id,
            event_type=event_type,
            cleared_at=cleared_at,
            now=now,
        )
    except Exception:
        logger.exception("evidence clips: closing a moment failed")


def on_camera_closed(clips: ClipRuntime | None, *, exam_id: uuid.UUID, camera_id: str) -> None:
    if clips is None or not clips.enabled:
        return
    try:
        clips.recorder.camera_closed(exam_id, camera_id)
    except Exception:
        logger.exception("evidence clips: closing a camera failed")
