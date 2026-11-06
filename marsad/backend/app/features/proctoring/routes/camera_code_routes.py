"""Route table: each path mapped to its handler in camera_code_controller."""

from fastapi import APIRouter

from app.features.proctoring.controllers import camera_code_controller
from app.features.proctoring.dto import (
    CameraTokenResponse,
    IssuedCameraCode,
    PairedCameraResponse,
)

router = APIRouter(prefix="/exams", tags=["exams"])

router.add_api_route(
    "/{exam_id}/camera-codes",
    camera_code_controller.issue_code,
    methods=["POST"],
    response_model=IssuedCameraCode,
    status_code=201,
)
router.add_api_route(
    "/{exam_id}/camera-codes",
    camera_code_controller.list_codes,
    methods=["GET"],
    response_model=list[CameraTokenResponse],
)
router.add_api_route(
    "/pair", camera_code_controller.pair, methods=["POST"], response_model=PairedCameraResponse
)
