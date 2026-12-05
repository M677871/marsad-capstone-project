from typing import Annotated

from fastapi import Depends

from app.features.admin.dto import (
    AccountResponse,
    AccountUpdateRequest,
    PartnerCreateRequest,
    PasswordChangeRequest,
)
from app.features.admin.services import account_service
from app.features.auth import AdminTokenResponse, get_admin_login_limiter, issue_admin_token
from app.shared.dependencies import AppSettings, DBSession, Now
from app.shared.middleware.authenticate import PlatformAdminUser
from app.shared.rate_limit import FailureRateLimiter

Limiter = Annotated[FailureRateLimiter, Depends(get_admin_login_limiter)]


async def list_accounts(admin: PlatformAdminUser, session: DBSession) -> list[AccountResponse]:
    return await account_service.list_accounts(session, admin)


async def add_partner(
    body: PartnerCreateRequest, admin: PlatformAdminUser, session: DBSession, settings: AppSettings
) -> AccountResponse:
    return await account_service.add_partner(
        session, admin, body, bcrypt_rounds=settings.bcrypt_rounds
    )


async def my_account(admin: PlatformAdminUser, session: DBSession) -> AccountResponse:
    return await account_service.my_account(session, admin)


async def update_my_account(
    body: AccountUpdateRequest, admin: PlatformAdminUser, session: DBSession, limiter: Limiter
) -> AccountResponse:
    return await account_service.update_my_account(session, admin, body, limiter)


async def change_my_password(
    body: PasswordChangeRequest,
    admin: PlatformAdminUser,
    session: DBSession,
    settings: AppSettings,
    limiter: Limiter,
    now: Now,
) -> AdminTokenResponse:
    """Changes your password, ends your other sessions, and hands this one a fresh token."""
    await account_service.change_my_password(
        session, admin, body, limiter, bcrypt_rounds=settings.bcrypt_rounds, now=now
    )
    token = issue_admin_token(
        admin.id,
        secret=settings.admin_jwt_secret.get_secret_value(),
        ttl_seconds=settings.admin_jwt_ttl_seconds,
        now=now,
    )
    return AdminTokenResponse(access_token=token, expires_in=settings.admin_jwt_ttl_seconds)
