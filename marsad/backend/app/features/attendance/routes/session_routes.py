"""Route table: each path mapped to its handler in session_controller."""

from fastapi import APIRouter, status

from app.features.attendance.controllers import session_controller
from app.features.attendance.dto import (
    AttendanceSessionResponse,
    FinalizeResponse,
    LiveSessionResponse,
    PendingSessionResponse,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])

router.add_api_route(
    "/sessions",
    session_controller.start,
    methods=["POST"],
    response_model=LiveSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/sessions/{session_id}",
    session_controller.live_state,
    methods=["GET"],
    response_model=LiveSessionResponse,
)
router.add_api_route(
    "/sessions/{session_id}/end",
    session_controller.end,
    methods=["POST"],
    response_model=AttendanceSessionResponse,
)
router.add_api_route(
    "/pending-finalization",
    session_controller.pending,
    methods=["GET"],
    response_model=list[PendingSessionResponse],
)
router.add_api_route(
    "/sessions/{session_id}/finalize",
    session_controller.finalize,
    methods=["POST"],
    response_model=FinalizeResponse,
)
