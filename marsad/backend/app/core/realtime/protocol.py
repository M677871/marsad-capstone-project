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
        raise RefusedError(
            "unauthorized" if exc.status_code == 401 else "forbidden", exc.message
        ) from exc
    except Exception as exc:
        logger.exception("websocket authentication failed unexpectedly")
        raise RefusedError("server_error", "Could not verify the session") from exc


async def _accept_if_allowed_origin(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    allowed: list[str] = websocket.app.state.settings.cors_origins
    if origin is not None and origin not in allowed:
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
    with suppress(WebSocketDisconnect, RuntimeError):
        await websocket.send_json(with_reason)
    await websocket.close(code=4401 if refusal.code == "unauthorized" else 4400)


def _is_close_request(text: str) -> bool:
    try:
        return bool(json.loads(text).get("type") == "close")
    except (ValueError, AttributeError):
        return False
