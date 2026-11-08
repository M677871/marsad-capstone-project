"""POST /api/auth/login: one sign-in for every user (2026-11-07; docs/ARCHITECTURE.md §3.2a)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.dependencies import SIS, AppSettings, DBSession, Now
from app.core.sis_client import SISLoginClient
from app.features.identity.dependencies import (
    get_dummy_password_hash,
    get_login_limiters,
    get_sis_login_client,
)
from app.features.identity.dto import LoginRequest, LoginResponse
from app.features.identity.services import LoginLimiters, login_service

router = APIRouter(tags=["identity"])


@router.post("/auth/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    request: Request,
    session: DBSession,
    settings: AppSettings,
    sis_client: SIS,
    now: Now,
    sis_login: Annotated[SISLoginClient, Depends(get_sis_login_client)],
    limiters: Annotated[LoginLimiters, Depends(get_login_limiters)],
    dummy_hash: Annotated[str, Depends(get_dummy_password_hash)],
) -> LoginResponse:
    """Sign in with an email (or username) and password: a Platform Admin locally, anyone else
    at the SIS in the background. Every refusal is the same 401; too many attempts, 429."""
    result = await login_service.log_in(
        session,
        identifier=body.identifier,
        password=body.password,
        client=request.client.host if request.client else "unknown",
        limiters=limiters,
        sis_login=sis_login,
        sis_client=sis_client,
        settings=settings,
        dummy_hash=dummy_hash,
        now=now,
    )
    return LoginResponse(kind=result.kind, access_token=result.token, expires_in=result.expires_in)
