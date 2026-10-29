"""Enrollment's routes, mounted in the order the API has always listed them."""

from fastapi import APIRouter

from app.features.enrollment.routes import face_enrollment_routes, student_routes

router = APIRouter()
router.include_router(student_routes.router)
router.include_router(face_enrollment_routes.router)

__all__ = ["router"]
