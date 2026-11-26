"""Route table: each path mapped to its handler in export_controller."""

from typing import Any

from fastapi import APIRouter
from fastapi.responses import Response

from app.features.reporting.workspace.controllers import export_controller
from app.features.reporting.workspace.services import export_service as export

router = APIRouter(prefix="/reports", tags=["reports"])

FILE_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "The file",
        "content": {export.CSV_MEDIA_TYPE: {}, export.XLSX_MEDIA_TYPE: {}},
    }
}


router.add_api_route(
    "/export/students",
    export_controller.export_students,
    methods=["GET"],
    response_class=Response,
    responses=FILE_RESPONSE,
)
router.add_api_route(
    "/export/matrix",
    export_controller.export_matrix,
    methods=["GET"],
    response_class=Response,
    responses=FILE_RESPONSE,
)
router.add_api_route(
    "/export/sessions",
    export_controller.export_sessions,
    methods=["GET"],
    response_class=Response,
    responses=FILE_RESPONSE,
)
router.add_api_route(
    "/export/exams",
    export_controller.export_exams,
    methods=["GET"],
    response_class=Response,
    responses=FILE_RESPONSE,
)
router.add_api_route(
    "/exams/{exam_id}/export",
    export_controller.export_exam_students,
    methods=["GET"],
    response_class=Response,
    responses=FILE_RESPONSE,
)
router.add_api_route(
    "/sessions/{session_id}/export",
    export_controller.export_session_students,
    methods=["GET"],
    response_class=Response,
    responses=FILE_RESPONSE,
)
