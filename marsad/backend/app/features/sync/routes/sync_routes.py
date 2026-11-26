"""Route table: each path mapped to its handler in sync_controller."""

from fastapi import APIRouter

from app.core.dto import SyncResultResponse
from app.features.sync.controllers import sync_controller

router = APIRouter(tags=["sync"])

router.add_api_route(
    "/sync", sync_controller.sync_my_university, methods=["POST"], response_model=SyncResultResponse
)
