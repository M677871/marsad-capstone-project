"""Route table: each path mapped to its handler in clip_controller."""

from __future__ import annotations

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from app.features.proctoring.clips.controllers import clip_controller
from app.features.proctoring.clips.dto import (
    ClipPolicyResponse,
    ClipResponse,
)
from app.features.proctoring.dto import ProctoringEventResponse

router = APIRouter(tags=["exams"])

router.add_api_route(
    "/proctoring/clip-policy",
    clip_controller.clip_policy,
    methods=["GET"],
    response_model=ClipPolicyResponse,
)
router.add_api_route(
    "/exams/{exam_id}/events/{event_id}/clip",
    clip_controller.clip_metadata,
    methods=["GET"],
    response_model=ClipResponse,
)
router.add_api_route(
    "/exams/{exam_id}/events/{event_id}/clip/stream",
    clip_controller.clip_stream,
    methods=["GET"],
    response_class=StreamingResponse,
    responses={
        200: {"content": {"video/mp4": {}}, "description": "The whole clip"},
        206: {"content": {"video/mp4": {}}, "description": "The requested byte range"},
        410: {"description": "Deleted by the retention policy"},
        416: {"description": "The range starts past the end of the clip"},
    },
)
router.add_api_route(
    "/exams/{exam_id}/flags",
    clip_controller.flag_incident,
    methods=["POST"],
    response_model=ProctoringEventResponse,
    status_code=status.HTTP_201_CREATED,
)
