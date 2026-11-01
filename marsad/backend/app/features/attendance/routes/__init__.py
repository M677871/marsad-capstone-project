"""Live attendance's routes, mounted in the order the API has always listed them."""

from fastapi import APIRouter

from app.features.attendance.routes import record_routes, session_routes

router = APIRouter()
router.include_router(session_routes.router)
router.include_router(record_routes.router)

__all__ = ["router"]
