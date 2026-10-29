"""Platform Admin: local login and university (tenant) onboarding. Never exposes university data."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.concurrency import run_in_threadpool

from app.core.auth import FailureRateLimiter, issue_admin_token, verify_password
from app.core.dependencies import (
    SIS,
    AppSettings,
    DBSession,
    PlatformAdminUser,
    Sync,
)
from app.core.dto import SyncResultResponse, raise_for_failed_sync
from app.core.errors import APIError
from app.features.admin.dependencies import get_admin_login_limiter, get_dummy_password_hash
from app.features.admin.dto import (
    AdminLoginRequest,
    AdminTokenResponse,
    OnboardResponse,
    UniversityCreateRequest,
    UniversityResponse,
    UniversityUpdateRequest,
)
from app.features.admin.repositories import platform_admin_repository, university_repository
from app.features.admin.services import onboard_university, require_university, university_service

router = APIRouter(prefix="/admin", tags=["platform-admin"])


@router.post("/auth/login", response_model=AdminTokenResponse)
async def admin_login(
    body: AdminLoginRequest,
    request: Request,
    session: DBSession,
    settings: AppSettings,
    limiter: Annotated[FailureRateLimiter, Depends(get_admin_login_limiter)],
) -> AdminTokenResponse:
    email = body.email.strip().lower()
    client = request.client.host if request.client else "unknown"
    limiter_key = f"{client}|{email}"
    # Counted as it arrives, not once bcrypt has answered: otherwise a burst sent all at once
    # passes the check before any of it is counted (measured in Phase 10: 20 guesses through a
    # limit of 5). A correct password clears the count below.
    if not limiter.admit(limiter_key):
        raise APIError(
            429,
            "too_many_attempts",
            "Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(settings.admin_login_window_seconds)},
        )

    admin = await platform_admin_repository.by_email(session, email)
    # Always run bcrypt (against a dummy hash for unknown emails) so timing reveals nothing.
    password_hash = admin.password_hash if admin else get_dummy_password_hash(request)
    valid = await run_in_threadpool(verify_password, body.password, password_hash)
    if admin is None or not valid:
        raise APIError(401, "invalid_credentials", "Invalid email or password")

    limiter.reset(limiter_key)
    admin.last_login_at = datetime.now(UTC)
    await session.commit()
    token = issue_admin_token(
        admin.id,
        secret=settings.admin_jwt_secret.get_secret_value(),
        ttl_seconds=settings.admin_jwt_ttl_seconds,
    )
    return AdminTokenResponse(access_token=token, expires_in=settings.admin_jwt_ttl_seconds)


@router.get("/universities", response_model=list[UniversityResponse])
async def list_universities(
    _admin: PlatformAdminUser, session: DBSession
) -> list[UniversityResponse]:
    universities = await university_repository.all_in_onboarding_order(session)
    return [UniversityResponse.model_validate(u) for u in universities]


@router.post("/universities", response_model=OnboardResponse, status_code=status.HTTP_201_CREATED)
async def create_university(
    body: UniversityCreateRequest,
    admin: PlatformAdminUser,
    session: DBSession,
    sis_client: SIS,
    sync_service: Sync,
) -> OnboardResponse:
    university, result = await onboard_university(
        session,
        sis_client,
        sync_service,
        sis_university_id=body.sis_university_id,
        timezone=body.timezone,
        admin=admin,
    )
    return OnboardResponse(
        university=UniversityResponse.model_validate(university),
        sync=SyncResultResponse.from_result(result),
    )


@router.patch("/universities/{university_id}", response_model=UniversityResponse)
async def update_university(
    university_id: uuid.UUID,
    body: UniversityUpdateRequest,
    _admin: PlatformAdminUser,
    session: DBSession,
) -> UniversityResponse:
    university = await university_service.update_university(session, university_id, body)
    return UniversityResponse.model_validate(university)


@router.post("/universities/{university_id}/sync", response_model=SyncResultResponse)
async def sync_university(
    university_id: uuid.UUID, _admin: PlatformAdminUser, session: DBSession, sync_service: Sync
) -> SyncResultResponse:
    await require_university(session, university_id)
    result = await sync_service.sync(university_id)
    raise_for_failed_sync(result)
    return SyncResultResponse.from_result(result)
