"""The exam camera: one exam's frames, one at a time (spec §4.5, plan §7.3).

`/ws/camera` (`app/ws.py`) authenticates the socket, with a user token or a room camera's
pairing code, and binds it to an exam. These two functions open the exam's live state and run
its loop: each frame goes into the camera's clip buffer, then detection, arrivals or the three
checks, then the ack.

Moved here from `ws/routes.py` in refactor Step 4a, unchanged.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.enums import ExamStatus
from app.core.inference import FaceInference, InferenceUnavailableError
from app.core.realtime.hub import EventHub
from app.core.realtime.protocol import MAX_FRAME_BYTES, _is_close_request
from app.features.proctoring import live as live_proctoring
from app.features.proctoring import service as exam_service
from app.features.proctoring.clips import hooks as clip_hooks
from app.features.proctoring.clips.runtime import ClipRuntime
from app.features.proctoring.live_state import LiveExamRegistry
from app.features.proctoring.models import ExamSession


async def _open_live_exam(
    session: AsyncSession,
    exam: ExamSession,
    settings: Settings,
    exams: LiveExamRegistry,
) -> Any:
    roster = await exam_service.exam_roster(session, exam)
    from sqlalchemy import select as _select

    from app.features.proctoring.models import ExamPreAttendance as _Pre

    seen = set(
        (
            await session.scalars(
                _select(_Pre.student_id).where(
                    _Pre.exam_session_id == exam.id, _Pre.first_detected_at.is_not(None)
                )
            )
        ).all()
    )
    return exams.open(
        exam_id=exam.id,
        university_id=exam.university_id,
        section_ids=frozenset(exam.course_section_ids),
        sections_by_student={entry.student_id: entry.section_id for entry in roster},
        names={entry.student_id: entry.name for entry in roster},
        recognised=seen,
        durations=live_proctoring.durations_from(settings),
    )


async def _stream_exam(
    websocket: WebSocket,
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    exam_id: uuid.UUID,
    live: Any,
    camera_id: str,
    pool: FaceInference,
    settings: Settings,
    hub: EventHub,
    model_version: str,
    clips: ClipRuntime | None = None,
) -> None:
    """One exam frame at a time: detect, decide, ack."""
    while True:
        try:
            message = await websocket.receive()
        except (WebSocketDisconnect, RuntimeError):
            return
        if message.get("type") == "websocket.disconnect":
            return

        payload = message.get("bytes")
        if payload is None:
            text = message.get("text")
            if text and _is_close_request(text):
                return
            continue

        if len(payload) > MAX_FRAME_BYTES:
            await websocket.send_json(
                {"type": "ack", "processed": False, "error": "frame_too_large"}
            )
            continue

        now = datetime.now(UTC)
        async with sessionmaker() as session:
            exam = await session.get(ExamSession, exam_id)
            if exam is None or exam.status is ExamStatus.ENDED:
                await websocket.send_json({"type": "session_closed"})
                return
            # Into the camera's short in-memory buffer before inference, so the frame that
            # confirms an event is already there when its clip starts (features/proctoring/clips).
            clip_hooks.on_frame(
                clips, exam_id=exam_id, camera_id=camera_id, jpeg=payload, received_at=now
            )
            # Embedding every face is only worth it while somebody might still arrive; once the
            # register is settled the checks need to know a face is THERE, not whose it is.
            embed = exam.status is ExamStatus.PRE_ATTENDANCE
            try:
                scene = await pool.detect_scene(payload, embed_faces=embed)
            except InferenceUnavailableError as exc:
                await websocket.send_json(
                    {"type": "error", "code": "model_unavailable", "message": str(exc)}
                )
                return
            if scene.error:
                await websocket.send_json({"type": "ack", "processed": False, "error": scene.error})
                continue

            result = await live_proctoring.process_exam_frame(
                session,
                exam=exam,
                live=live,
                camera_id=camera_id,
                faces=[(f.box, f.probability, f.embedding) for f in scene.faces],
                people=[(o.box, o.confidence) for o in scene.people],
                phones=[(o.box, o.confidence) for o in scene.phones],
                settings=settings,
                model_version=model_version,
                hub=hub,
                now=now,
                clips=clips,
            )

        await websocket.send_json(
            {
                "type": "ack",
                "processed": True,
                "faces": result.faces,
                "people": result.people,
                "phones": result.phones,
                "arrived": [str(sid) for sid in result.arrived],
                "events_opened": result.events_opened,
                "pending": result.pending,
            }
        )
