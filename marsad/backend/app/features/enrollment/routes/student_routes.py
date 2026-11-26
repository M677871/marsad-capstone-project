"""Route table: each path mapped to its handler in student_controller."""

from fastapi import APIRouter

from app.features.enrollment.controllers import student_controller
from app.features.enrollment.dto import (
    EnrolledStudentsResponse,
)

router = APIRouter(tags=["enrollment"])

router.add_api_route(
    "/students",
    student_controller.list_students,
    methods=["GET"],
    response_model=EnrolledStudentsResponse,
)
