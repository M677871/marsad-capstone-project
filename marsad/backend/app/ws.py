"""WebSocket endpoints (plan §7.3, D-RT-1).

Two sockets:

* **`/ws/camera`** — a camera streams JPEG frames and gets an ack per frame. It serves both
  live attendance and exam proctoring: the `bind` message says which, and a paired room camera
  authenticates with its exam code instead of a user token.
* **`/ws/events`** — instructors and directors receive live marks, suggestions and proctoring
  events.

**Authentication is the first message, never the URL.** Browsers cannot set headers on a
WebSocket handshake, and a token in the query string ends up in access logs and
`document.referrer` — the same reason the SIS login puts its token in the fragment (§6.2).

**Back-pressure:** the server acks each frame and the client sends the next one only after the
ack. At most one frame is in flight per camera, so a slow CPU slows the capture rate instead of
growing an unbounded queue of stale frames. Attendance does not benefit from old frames.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.enums import AttendanceSessionStatus, ExamStatus, Role
from app.core.identity.principal import Principal
from app.core.inference import InferencePool, InferenceUnavailableError
from app.core.rate_limit import FailureRateLimiter
from app.core.realtime.hub import EventHub
from app.core.realtime.protocol import (
    RefusedError,
    _accept_if_allowed_origin,
    _authenticate,
    _close,
)
from app.features.attendance import service as attendance_service
from app.features.attendance.camera import _open_live, _stream
from app.features.attendance.live_state import LiveSessionRegistry
from app.features.attendance.models import AttendanceSession
from app.features.proctoring import service as exam_service
from app.features.proctoring.camera import _open_live_exam, _stream_exam
from app.features.proctoring.clips import hooks as clip_hooks
from app.features.proctoring.clips.runtime import ClipRuntime
from app.features.proctoring.live_state import LiveExamRegistry
from app.features.proctoring.models import ExamSession

logger = logging.getLogger("app.ws")

router = APIRouter()


@router.websocket("/ws/events")
async def events_socket(websocket: WebSocket) -> None:
    """Live attendance events for the sections the caller can see."""
    if not await _accept_if_allowed_origin(websocket):
        return
    sessionmaker: async_sessionmaker[AsyncSession] = websocket.app.state.db.sessionmaker
    hub: EventHub = websocket.app.state.event_hub

    try:
        async with sessionmaker() as session:
            principal = await _authenticate(websocket, session)
            if principal.role is Role.STUDENT:
                # Attendance events are about other people; a student has nothing to receive.
                raise RefusedError(
                    "forbidden", "Only instructors and directors receive live events"
                )
            sections = await attendance_service.visible_section_ids(session, principal)
    except RefusedError as refusal:
        await _close(websocket, refusal)
        return
    except WebSocketDisconnect:
        # Gone before saying who it was: an ordinary close, not an error (Phase 10 log audit).
        return

    async with hub.subscribe(
        university_id=principal.university.id, section_ids=frozenset(sections)
    ) as subscriber:
        try:
            await websocket.send_json({"type": "ready", "sections": len(sections)})
            async for event in hub.events(subscriber):
                await websocket.send_json(event.as_message())
        except (WebSocketDisconnect, RuntimeError):
            logger.debug("events socket closed")


@router.websocket("/ws/camera")
async def camera_socket(websocket: WebSocket) -> None:
    """Receive JPEG frames for one attendance session or one exam."""
    if not await _accept_if_allowed_origin(websocket):
        return
    app = websocket.app
    sessionmaker: async_sessionmaker[AsyncSession] = app.state.db.sessionmaker
    settings: Settings = app.state.settings
    pool: InferencePool = app.state.inference_pool
    hub: EventHub = app.state.event_hub
    clips: ClipRuntime | None = getattr(app.state, "clips", None)

    try:
        async with sessionmaker() as session:
            binding = await _authenticate_camera(websocket, session)
            try:
                info = await pool.start()
            except InferenceUnavailableError as exc:
                raise RefusedError("model_unavailable", str(exc)) from exc
    except RefusedError as refusal:
        await _close(websocket, refusal)
        return
    except WebSocketDisconnect:
        return  # gone before it was bound: an ordinary close

    try:
        await websocket.send_json(
            {
                "type": "bound",
                "kind": binding.kind,
                "session_id": str(binding.session_id),
                "camera_id": binding.camera_id,
                "model_version": info.model_version,
            }
        )
        if binding.kind == "attendance":
            await _stream(
                websocket,
                sessionmaker=sessionmaker,
                attendance_id=binding.session_id,
                live=binding.live,
                pool=pool,
                settings=settings,
                hub=hub,
                model_version=info.model_version,
            )
        else:
            await _stream_exam(
                websocket,
                sessionmaker=sessionmaker,
                exam_id=binding.session_id,
                live=binding.live,
                camera_id=binding.camera_id,
                pool=pool,
                settings=settings,
                hub=hub,
                model_version=info.model_version,
                clips=clips,
            )
    except WebSocketDisconnect:
        # The page closed with a frame still in flight — every "End session" click does. The
        # frame was processed; only its ack had nowhere to go (Phase 10 log audit).
        logger.debug("camera socket closed mid-frame")
    finally:
        if binding.kind == "attendance":
            binding.live.cameras = max(0, binding.live.cameras - 1)
        else:
            # No more frames from this camera: its clips finish with what arrived, and its
            # frame buffer is dropped from memory.
            clip_hooks.on_camera_closed(
                clips, exam_id=binding.session_id, camera_id=binding.camera_id
            )


@dataclass
class _Binding:
    kind: str
    session_id: uuid.UUID
    camera_id: str
    live: Any


async def _authenticate_camera(websocket: WebSocket, session: AsyncSession) -> _Binding:
    """First message authenticates, second binds.

    Two credentials are accepted, and they are not equivalent:

    * `{"type": "auth", "token": ...}` — an instructor or director, who may stream into any
      session they could manage;
    * `{"type": "camera_code", "code": ...}` — a paired room camera, which may stream into
      exactly one exam and can do nothing else at all.
    """
    app = websocket.app
    settings: Settings = app.state.settings
    registry: LiveSessionRegistry = app.state.live_sessions
    exams: LiveExamRegistry = app.state.live_exams

    try:
        message = await websocket.receive_json()
    except (ValueError, TypeError) as exc:
        raise RefusedError("bad_auth", "The first message must be JSON") from exc
    if not isinstance(message, dict):
        raise RefusedError("bad_auth", "The first message must be an object")

    if message.get("type") == "camera_code":
        code = message.get("code")
        if not isinstance(code, str) or not code:
            raise RefusedError("bad_auth", "A pairing code is required")
        # The same per-client cap as POST /api/exams/pair: this is the other way to spend a bcrypt
        # check per live code without logging in.
        limiter: FailureRateLimiter = app.state.camera_pair_limiter
        client = websocket.client.host if websocket.client else "unknown"
        if not limiter.admit(client):
            raise RefusedError(
                "too_many_attempts",
                "Too many pairing attempts from this device. Wait a few minutes and try again.",
            )
        try:
            exam, token = await exam_service.redeem_camera_code(
                session, code, now=app.state.clock()
            )
        except Exception as exc:
            raise RefusedError("invalid_camera_code", "That pairing code is not valid") from exc
        limiter.reset(client)
        live = await _open_live_exam(session, exam, settings, exams)
        return _Binding("exam", exam.id, f"paired:{token.id}", live)

    principal = await _authenticate(websocket, session, message)
    if principal.role is Role.STUDENT:
        raise RefusedError("forbidden", "Only instructors and directors may stream a camera")

    target = await _bind(websocket, session, principal)
    if isinstance(target, ExamSession):
        live = await _open_live_exam(session, target, settings, exams)
        return _Binding("exam", target.id, f"user:{principal.sis_user_id}", live)

    live = await _open_live(session, target, settings, registry)
    live.cameras += 1
    return _Binding("attendance", target.id, f"user:{principal.sis_user_id}", live)


async def _bind(
    websocket: WebSocket, session: AsyncSession, principal: Principal
) -> AttendanceSession | ExamSession:
    """Second message: `{"type": "bind", "session_id": ..., "session_kind": attendance|exam}`."""
    try:
        message = await websocket.receive_json()
    except (ValueError, TypeError) as exc:
        raise RefusedError("bad_bind", "Expected a bind message") from exc
    if not isinstance(message, dict) or message.get("type") != "bind":
        raise RefusedError("bad_bind", "The second message must be {type: 'bind', session_id: ...}")
    try:
        session_id = uuid.UUID(str(message.get("session_id")))
    except ValueError as exc:
        raise RefusedError("bad_bind", "session_id must be a UUID") from exc

    kind = message.get("session_kind", "attendance")
    if kind == "exam":
        exam = await session.get(ExamSession, session_id)
        if exam is None or not await exam_service.can_manage(session, principal, exam):
            raise RefusedError("session_not_found", "No such exam session")
        if exam.status is ExamStatus.ENDED:
            raise RefusedError("session_not_active", "That exam has ended")
        return exam

    attendance = await session.get(AttendanceSession, session_id)
    if attendance is None or not await attendance_service.can_manage(
        session, principal, attendance
    ):
        raise RefusedError("session_not_found", "No such attendance session")
    if attendance.status is not AttendanceSessionStatus.ACTIVE:
        raise RefusedError("session_not_active", "That session is no longer taking attendance")
    return attendance
