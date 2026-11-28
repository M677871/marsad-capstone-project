from fastapi import APIRouter, status

from app.core.dto import SyncResultResponse
from app.features.admin.controllers import account_controller, admin_controller
from app.features.admin.dto import (
    AccountResponse,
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
# Accounts (Settings). Every account may list them and add a partner; an account changes only
# itself. There is deliberately no route that changes or removes another account.
router.add_api_route(
    "/accounts",
    account_controller.list_accounts,
    methods=["GET"],
    response_model=list[AccountResponse],
)
router.add_api_route(
    "/accounts",
    account_controller.add_partner,
    methods=["POST"],
    response_model=AccountResponse,
    status_code=status.HTTP_201_CREATED,
)
router.add_api_route(
    "/account", account_controller.my_account, methods=["GET"], response_model=AccountResponse
)
router.add_api_route(
    "/account",
    account_controller.update_my_account,
    methods=["PATCH"],
    response_model=AccountResponse,
)
router.add_api_route(
    "/account/password",
    account_controller.change_my_password,
    methods=["POST"],
    response_model=AdminTokenResponse,
)
router.add_api_route(
    "/universities/{university_id}/sync",
    admin_controller.sync_university,
    methods=["POST"],
    response_model=SyncResultResponse,
)
