from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from app.shared.config import Settings


def install_cors(app: FastAPI, settings: Settings) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Range"],
        expose_headers=["Content-Disposition", "Content-Range"],
    )


async def _accept_if_allowed_origin(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    allowed: list[str] = websocket.app.state.settings.cors_origins
    if origin is not None and origin not in allowed:
        await websocket.close(code=1008)
        return False
    await websocket.accept()
    return True
