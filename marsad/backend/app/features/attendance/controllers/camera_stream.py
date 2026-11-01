"""The attendance camera: one session's frames, one at a time (spec §4.4, plan §7.3).

`/ws/camera` (features/realtime) authenticates the socket and binds it to a session. These two
functions open that session's live state and run its loop: receive a JPEG, embed the faces, mark
or suggest, ack. The client sends the next frame only after the ack.

Moved here from `ws/routes.py` in refactor Step 4a, unchanged.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.enums import AttendanceSessionStatus
from app.core.inference import FaceInference, InferenceUnavailableError
from app.core.realtime.hub import EventHub
from app.core.realtime.protocol import MAX_FRAME_BYTES, _is_close_request
from app.features.attendance.models import AttendanceSession
from app.features.attendance.repositories import session_repository
from app.features.attendance.services import attendance_service
from app.features.attendance.services import live_attendance_service as live_attendance
from app.features.attendance.services.live_session_registry import LiveSessionRegistry


async def open_live_session(
    session: AsyncSession,
    attendance: AttendanceSession,
    settings: Settings,
    registry: LiveSessionRegistry,
) -> Any:
    roster = await attendance_service.session_roster(session, attendance)
    records = await attendance_service.records_for(session, attendance)
    return registry.open(
        session_id=attendance.id,
        university_id=attendance.university_id,
        section_ids=frozenset(attendance.section_ids),
        sections_by_student={entry.student_id: entry.section_id for entry in roster},
        names={entry.student_id: entry.name for entry in roster},
        already_present={record.student_id for record in records},
        thresholds=live_attendance.thresholds_from(settings),
        confirm_k=settings.confirm_k,
        window_seconds=settings.confirm_window_seconds,
    )


async def stream_frames(
    websocket: WebSocket,
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    attendance_id: uuid.UUID,
    live: Any,
    pool: FaceInference,
    settings: Settings,
    hub: EventHub,
    model_version: str,
) -> None:
    """One frame at a time: receive, process, ack. The client waits for the ack."""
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
            continue  # ignore anything that is not a frame

        if len(payload) > MAX_FRAME_BYTES:
            await websocket.send_json(
                {"type": "ack", "processed": False, "error": "frame_too_large"}
            )
            continue

        now = datetime.now(UTC)
        try:
            photos = await pool.embed_photos([payload])
        except InferenceUnavailableError as exc:
            await websocket.send_json(
                {"type": "error", "code": "model_unavailable", "message": str(exc)}
            )
            return

        faces = photos[0].faces
        embeddings = [face.embedding for face in faces]
        async with sessionmaker() as session:
            attendance = await session_repository.get(session, attendance_id)
            if attendance is None or attendance.status is not AttendanceSessionStatus.ACTIVE:
                await websocket.send_json({"type": "session_closed"})
                return
            result = await live_attendance.process_frame(
                session,
                attendance=attendance,
                live=live,
                embeddings=embeddings,
                settings=settings,
                model_version=model_version,
                hub=hub,
                now=now,
            )

        await websocket.send_json(
            {
                "type": "ack",
                "processed": True,
                "faces": result.faces,
                "marked": [str(sid) for sid in result.marked],
                "suggested": [str(sid) for sid in result.suggested],
                "unmatched": result.unmatched,
            }
        )
