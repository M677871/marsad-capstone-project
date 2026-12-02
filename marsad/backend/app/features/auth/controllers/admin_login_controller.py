from typing import Annotated

from fastapi import Depends, Request

from app.features.auth.dependencies.login_dependencies import (
    get_admin_login_limiter,
    get_dummy_password_hash,
)
from app.features.auth.dto.admin_auth_dto import AdminLoginRequest, AdminTokenResponse
from app.features.auth.services import admin_login_service
from app.shared.dependencies import AppSettings, DBSession, Now
from app.shared.rate_limit import FailureRateLimiter


async def admin_login(
    body: AdminLoginRequest,
    request: Request,
    session: DBSession,
    settings: AppSettings,
    limiter: Annotated[FailureRateLimiter, Depends(get_admin_login_limiter)],
    now: Now,
) -> AdminTokenResponse:
    token = await admin_login_service.log_in_admin(
        session,
        email=body.email,
        password=body.password,
        client=request.client.host if request.client else "unknown",
        limiter=limiter,
        settings=settings,
        dummy_hash=get_dummy_password_hash(request),
        now=now,
    )
    return AdminTokenResponse(access_token=token, expires_in=settings.admin_jwt_ttl_seconds)
