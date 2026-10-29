"""Realtime (plan §7.3, D-RT-1): the WebSocket endpoints `/ws/events` and `/ws/camera`.

What other code may use: the router. The socket protocol and the event hub are core
(core/realtime/); the camera loops these sockets drive belong to attendance and proctoring,
reached through their surfaces.
"""

from app.features.realtime.routes import router

__all__ = ["router"]
