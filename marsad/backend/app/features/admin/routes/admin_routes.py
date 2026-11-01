"""Route table: each path mapped to its handler in admin_controller."""

from fastapi import APIRouter, status

from app.core.dto import SyncResultResponse
from app.features.admin.controllers import admin_controller
from app.features.admin.dto import (
    AdminTokenResponse,
    OnboardResponse,
    UniversityResponse,
)

router = APIRouter(prefix="/admin", tags=["platform-admin"])

router.add_api_route(
    "/auth/login", admin_controller.admin_login, methods=["POST"], response_model=AdminTokenResponse
)
router.add_api_route(
    "/universities",
    admin_controller.list_universities,
    methods=["GET"],
    response_model=list[UniversityResponse],
)
router.add_api_route(
    "/universities",
    admin_controller.create_university,
    methods=["POST"],
    response_model=OnboardResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/universities/{university_id}",
    admin_controller.update_university,
    methods=["PATCH"],
    response_model=UniversityResponse,
)
router.add_api_route(
    "/universities/{university_id}/sync",
    admin_controller.sync_university,
    methods=["POST"],
    response_model=SyncResultResponse,
)
