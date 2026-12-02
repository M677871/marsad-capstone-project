from typing import Annotated

from fastapi import Depends, Request

from app.features.auth.dependencies.login_dependencies import (
    get_dummy_password_hash,
    get_login_limiters,
    get_sis_login_client,
)
from app.features.auth.dto.login_dto import LoginRequest, LoginResponse
from app.features.auth.services import login_service
from app.features.auth.services.login_service import LoginLimiters
from app.features.sis import SIS, SISLoginClient
from app.shared.dependencies import AppSettings, DBSession, Now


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
