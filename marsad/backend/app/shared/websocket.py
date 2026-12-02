"""WebSocket plumbing shared by the camera and events sockets."""

import json
from contextlib import suppress
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

MAX_FRAME_BYTES = 4 * 1024 * 1024


class RefusedError(Exception):
    """Close the socket with a reason the page can display."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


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
