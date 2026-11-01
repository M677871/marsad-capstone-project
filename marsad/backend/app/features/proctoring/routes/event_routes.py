"""Route table: each path mapped to its handler in event_controller."""

from fastapi import APIRouter

from app.features.proctoring.controllers import event_controller
from app.features.proctoring.dto import ProctoringEventResponse

router = APIRouter(prefix="/exams", tags=["exams"])

router.add_api_route(
    "/{exam_id}/events",
    event_controller.list_events,
    methods=["GET"],
    response_model=list[ProctoringEventResponse],
)
router.add_api_route(
    "/{exam_id}/events/{event_id}",
    event_controller.review,
    methods=["PATCH"],
    response_model=ProctoringEventResponse,
)
