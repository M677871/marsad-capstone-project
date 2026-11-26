"""Route table: each path mapped to its handler in health_controller."""

from fastapi import APIRouter

from app.features.health.controllers import health_controller
from app.features.health.dto import HealthResponse

router = APIRouter(tags=["health"])

router.add_api_route(
    "/health", health_controller.health, methods=["GET"], response_model=HealthResponse
)
