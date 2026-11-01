"""Route table: each path mapped to its handler in record_controller."""

from fastapi import APIRouter

from app.features.attendance.controllers import record_controller
from app.features.attendance.dto import (
    AttendanceRecordResponse,
    LiveSessionResponse,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])

router.add_api_route(
    "/sessions/{session_id}/records/{student_id}",
    record_controller.override,
    methods=["PATCH"],
    response_model=AttendanceRecordResponse,
)
router.add_api_route(
    "/sessions/{session_id}/suggestions/{student_id}",
    record_controller.decide_suggestion,
    methods=["POST"],
    response_model=LiveSessionResponse,
)
router.add_api_route(
    "/sessions/{session_id}/records/{student_id}/confirm",
    record_controller.confirm,
    methods=["POST"],
    response_model=AttendanceRecordResponse,
)
