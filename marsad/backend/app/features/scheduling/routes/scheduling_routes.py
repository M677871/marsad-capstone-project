"""Route table: each path mapped to its handler in scheduling_controller."""

from fastapi import APIRouter, status

from app.features.scheduling.controllers import scheduling_controller
from app.features.scheduling.dto import (
    AdhocSessionResponse,
    CurrentSessionResponse,
    DashboardResponse,
)

router = APIRouter(tags=["scheduling"])

router.add_api_route(
    "/dashboard/today",
    scheduling_controller.get_today,
    methods=["GET"],
    response_model=DashboardResponse,
)
router.add_api_route(
    "/attendance/current",
    scheduling_controller.get_current_session,
    methods=["GET"],
    response_model=CurrentSessionResponse,
)
router.add_api_route(
    "/adhoc-sessions",
    scheduling_controller.list_adhoc_sessions,
    methods=["GET"],
    response_model=list[AdhocSessionResponse],
)
router.add_api_route(
    "/adhoc-sessions",
    scheduling_controller.create_adhoc_session,
    methods=["POST"],
    response_model=AdhocSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/adhoc-sessions/{adhoc_id}",
    scheduling_controller.delete_adhoc_session,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
)
