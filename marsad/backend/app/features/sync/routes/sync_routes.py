from fastapi import APIRouter

from app.features.sync.controllers import sync_controller
from app.features.sync.dto.sync_dto import SyncResultResponse

router = APIRouter(tags=["sync"])

router.add_api_route(
    "/sync", sync_controller.sync_my_university, methods=["POST"], response_model=SyncResultResponse
)
