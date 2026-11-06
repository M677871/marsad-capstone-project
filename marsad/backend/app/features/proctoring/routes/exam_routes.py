"""Route table: each path mapped to its handler in exam_controller."""

from fastapi import APIRouter, status

from app.features.proctoring.controllers import exam_controller
from app.features.proctoring.dto import (
    ExamAwaitingReviewResponse,
    ExamSessionResponse,
    LiveExamResponse,
)

router = APIRouter(prefix="/exams", tags=["exams"])

router.add_api_route(
    "",
    exam_controller.start,
    methods=["POST"],
    response_model=LiveExamResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "", exam_controller.list_active, methods=["GET"], response_model=list[ExamSessionResponse]
)
router.add_api_route(
    "/awaiting-review",
    exam_controller.list_awaiting_review,
    methods=["GET"],
    response_model=list[ExamAwaitingReviewResponse],
)
router.add_api_route(
    "/{exam_id}", exam_controller.get_exam, methods=["GET"], response_model=LiveExamResponse
)
router.add_api_route(
    "/{exam_id}/close-grace",
    exam_controller.close_grace,
    methods=["POST"],
    response_model=LiveExamResponse,
)
router.add_api_route(
    "/{exam_id}/end", exam_controller.end, methods=["POST"], response_model=LiveExamResponse
)
