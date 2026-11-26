from fastapi import APIRouter

from app.features.identity.controllers import login_controller
from app.features.identity.dto import LoginResponse

router = APIRouter(tags=["identity"])

router.add_api_route(
    "/auth/login", login_controller.login, methods=["POST"], response_model=LoginResponse
)
