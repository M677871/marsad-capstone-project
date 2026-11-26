from fastapi import Request

from app.features.attendance.services.live_session_registry import LiveSessionRegistry


def get_live_sessions(request: Request) -> LiveSessionRegistry:
    registry: LiveSessionRegistry = request.app.state.live_sessions
    return registry
