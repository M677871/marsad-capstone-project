"""Exam proctoring's routes, mounted in the order the API has always listed them."""

from fastapi import APIRouter

from app.features.proctoring.routes import camera_code_routes, event_routes, exam_routes

router = APIRouter()
router.include_router(exam_routes.router)
router.include_router(event_routes.router)
router.include_router(camera_code_routes.router)

__all__ = ["router"]
