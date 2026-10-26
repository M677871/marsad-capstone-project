"""FastAPI dependencies: app-scoped services and the two separate authentication guards."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import verify_admin_token, verify_sis_token
from app.core.config import Settings
from app.core.database import get_session
from app.core.enums import Role
from app.core.errors import APIError
from app.core.identity.platform_admin import PlatformAdmin
from app.core.identity.principal import Principal, resolve_principal
from app.core.reference.sync import SyncService
from app.core.sis_client import SISClient


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_now(request: Request) -> datetime:
    """The current time, from the application's clock.

    Everything time-dependent reads it through here so tests can freeze it: "what is happening
    now" and "has this session ended" are the two questions this platform is built around, and
    neither can be tested against a real wall clock.
    """
    now: datetime = request.app.state.clock()
    return now


def get_sis_client(request: Request) -> SISClient:
    client: SISClient = request.app.state.sis_client
    return client


def get_sync_service(request: Request) -> SyncService:
    service: SyncService = request.app.state.sync_service
    return service


DBSession = Annotated[AsyncSession, Depends(get_session)]
Now = Annotated[datetime, Depends(get_now)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
SIS = Annotated[SISClient, Depends(get_sis_client)]
Sync = Annotated[SyncService, Depends(get_sync_service)]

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
    """Accepts ONLY a Mrsad-issued Platform Admin token (never an SIS token)."""
    token = _bearer_token(credentials)
    admin_id = verify_admin_token(token, secret=settings.admin_jwt_secret.get_secret_value())
    admin = await session.get(PlatformAdmin, admin_id)
    if admin is None:
        raise APIError(
            401,
            "invalid_token",
            "Invalid Platform Admin session token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return admin


PlatformAdminUser = Annotated[PlatformAdmin, Depends(require_platform_admin)]
