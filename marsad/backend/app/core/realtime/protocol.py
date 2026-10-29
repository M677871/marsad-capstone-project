"""The WebSocket protocol both sockets share (plan §7.3, D-RT-1).

* **Only allowlisted pages may open a socket.** CORS does not cover WebSockets, so the handshake
  itself checks the Origin against the CORS list and is refused before it is accepted.
* **Authentication is the first message, never the URL**, and it is the same SIS-token check as
  every HTTP request (`core/auth.py`).
* **A refusal closes the socket with a reason the page can display.**
* **A frame has a size limit**, and either side may ask to close with a `close` message.

Moved here from `ws/routes.py` in refactor Step 4a, unchanged; `app/ws.py` keeps the two
endpoints, and each feature's camera loop lives in its own `camera.py`.
"""

from __future__ import annotations

import json
import logging
from contextlib import suppress
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import verify_sis_token
from app.core.config import Settings
from app.core.errors import APIError
from app.core.identity.services.principal import Principal, resolve_principal
from app.core.reference.services.sync import SyncService
from app.core.sis_client import SISClient

logger = logging.getLogger("app.ws")

#: Bigger than any sane 720p JPEG; a frame past this is a mistake or an attack, not a photo.
MAX_FRAME_BYTES = 4 * 1024 * 1024


AUTH_TIMEOUT_SECONDS = 15.0


class RefusedError(Exception):
    """Close the socket with a reason the page can display."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


async def _authenticate(
    websocket: WebSocket, session: AsyncSession, message: Any | None = None
) -> Principal:
    """`{"type": "auth", "token": "<SIS JWT>"}`, read already or read here."""
    if message is None:
        try:
            message = await websocket.receive_json()
        except (ValueError, TypeError) as exc:
            raise RefusedError("bad_auth", "The first message must be JSON") from exc
    if not isinstance(message, dict) or message.get("type") != "auth":
        raise RefusedError("bad_auth", "The first message must be {type: 'auth', token: ...}")

    token = message.get("token")
    if not isinstance(token, str) or not token:
        raise RefusedError("bad_auth", "A token is required")

    settings: Settings = websocket.app.state.settings
    sis_client: SISClient = websocket.app.state.sis_client
    sync_service: SyncService = websocket.app.state.sync_service
    try:
        claims = await verify_sis_token(
            token,
            sis_client,
            issuer=settings.sis_jwt_issuer,
            audience=settings.sis_jwt_audience,
        )
        return await resolve_principal(session, sync_service, token, claims)
    except APIError as exc:
        # A refused token, an un-onboarded university, an unknown user: the caller's problem,
        # and the message is already written for them.
        raise RefusedError(
            "unauthorized" if exc.status_code == 401 else "forbidden", exc.message
        ) from exc
    except Exception as exc:
        # Anything else is ours, not theirs. Saying "unauthorized" here would send somebody
        # hunting for a token problem that does not exist.
        logger.exception("websocket authentication failed unexpectedly")
        raise RefusedError("server_error", "Could not verify the session") from exc


async def _accept_if_allowed_origin(websocket: WebSocket) -> bool:
    """Accept the handshake only from an allowlisted browser origin.

    CORS does not apply to WebSockets: a browser will open a socket to any server from any page,
    and CORSMiddleware never sees it. Authentication here is the first message rather than a
    cookie, so a foreign page could not use a socket without a token anyway — but checking the
    Origin header is the defence the platform can actually make, and it keeps "which pages may
    talk to this API" one list instead of two. A client that sends no Origin at all is not a
    browser page (a paired-camera script, a test) and is judged by its first message alone.
    """
    origin = websocket.headers.get("origin")
    allowed: list[str] = websocket.app.state.settings.cors_origins
    if origin is not None and origin not in allowed:
        # Closing before accept() refuses the handshake with HTTP 403.
        await websocket.close(code=1008)
        return False
    await websocket.accept()
    return True


async def _close(websocket: WebSocket, refusal: RefusedError) -> None:
    with_reason: dict[str, Any] = {
        "type": "error",
        "code": refusal.code,
        "message": refusal.message,
    }
    with suppress(WebSocketDisconnect, RuntimeError):  # the client may already be gone
        await websocket.send_json(with_reason)
    await websocket.close(code=4401 if refusal.code == "unauthorized" else 4400)


def _is_close_request(text: str) -> bool:
    try:
        return bool(json.loads(text).get("type") == "close")
    except (ValueError, AttributeError):
        return False
