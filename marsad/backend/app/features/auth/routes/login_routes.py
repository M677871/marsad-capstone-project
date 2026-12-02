from fastapi import APIRouter

from app.features.auth.controllers import admin_login_controller, login_controller
from app.features.auth.dto import AdminTokenResponse, LoginResponse

# University users (any role): their password goes once to the SIS, server to server.
login_router = APIRouter(tags=["identity"])
login_router.add_api_route(
    "/auth/login", login_controller.login, methods=["POST"], response_model=LoginResponse
)

# The Platform Admin: checked locally, never sent to the SIS.
admin_login_router = APIRouter(prefix="/admin", tags=["platform-admin"])
admin_login_router.add_api_route(
    "/auth/login",
    admin_login_controller.admin_login,
    methods=["POST"],
    response_model=AdminTokenResponse,
)
