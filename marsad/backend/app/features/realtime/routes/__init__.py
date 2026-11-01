"""The two WebSocket endpoints, `/ws/events` and `/ws/camera`."""

from app.features.realtime.routes.websocket_routes import router

__all__ = ["router"]
