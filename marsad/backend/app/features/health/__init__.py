"""Health: GET /api/health, liveness and readiness."""

from app.features.health.routes import router

__all__ = ["router"]
