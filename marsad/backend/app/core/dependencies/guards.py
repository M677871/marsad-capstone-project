from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.auth import verify_admin_token_claims, verify_sis_token
from app.core.dependencies.providers import SIS, AppSettings, DBSession, Sync
from app.core.enums import Role
from app.core.errors import APIError
from app.core.identity.models.platform_admin import PlatformAdmin
from app.core.identity.services.principal import Principal, resolve_principal

_bearer = HTTPBearer(auto_error=False)


def _bearer_token(credentials: HTTPAuthorizationCredentials | None) -> str:
    if credentials is None or not credentials.credentials:
        raise APIError(
            401,
            "missing_token",
            "A bearer token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


async def require_university_user(
    session: DBSession,
    settings: AppSettings,
    sis_client: SIS,
    sync_service: Sync,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    """Accepts ONLY an SIS-issued RS256 token (never a Platform Admin token)."""
    token = _bearer_token(credentials)
    claims = await verify_sis_token(
        token, sis_client, issuer=settings.sis_jwt_issuer, audience=settings.sis_jwt_audience
    )
    return await resolve_principal(session, sync_service, token, claims)


UniversityUser = Annotated[Principal, Depends(require_university_user)]


def require_roles(*roles: Role) -> Callable[[Principal], Awaitable[Principal]]:
    async def dependency(principal: UniversityUser) -> Principal:
        if principal.role not in roles:
            raise APIError(403, "forbidden", "Your role does not allow this action")
        return principal

    return dependency


DirectorUser = Annotated[Principal, Depends(require_roles(Role.DIRECTOR))]
TeachingUser = Annotated[Principal, Depends(require_roles(Role.INSTRUCTOR, Role.DIRECTOR))]


async def require_platform_admin(
    session: DBSession,
    settings: AppSettings,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> PlatformAdmin:
    """Accepts ONLY a Marsad-issued Platform Admin token (never an SIS token)."""
    token = _bearer_token(credentials)
    claims = verify_admin_token_claims(token, secret=settings.admin_jwt_secret.get_secret_value())
    admin = await session.get(PlatformAdmin, claims.admin_id)
    if admin is None:
        raise APIError(
            401,
            "invalid_token",
            "Invalid Platform Admin session token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # A session that began before the holder's last password change ends with that change.
    if admin.password_changed_at is not None and claims.issued_at < admin.password_changed_at:
        raise APIError(
            401,
            "session_ended",
            "This session ended when the account's password was changed",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return admin


PlatformAdminUser = Annotated[PlatformAdmin, Depends(require_platform_admin)]
