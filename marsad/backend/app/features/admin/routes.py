"""Platform Admin: local login and university (tenant) onboarding. Never exposes university data."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app.core.auth import issue_admin_token
from app.core.deps import (
    SIS,
    AppSettings,
    DBSession,
    PlatformAdminUser,
    Sync,
)
from app.core.errors import APIError
from app.core.identity.platform_admin import PlatformAdmin
from app.core.passwords import verify_password
from app.core.rate_limit import FailureRateLimiter
from app.core.reference.tenant import University
from app.core.schemas import SyncResultResponse, raise_for_failed_sync
from app.features.admin.deps import get_admin_login_limiter
from app.features.admin.schemas import (
    AdminLoginRequest,
    AdminTokenResponse,
    OnboardResponse,
    UniversityCreateRequest,
    UniversityResponse,
    UniversityUpdateRequest,
)
from app.features.admin.tenants import onboard_university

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

    admin = await session.scalar(select(PlatformAdmin).where(PlatformAdmin.email == email))
    # Always run bcrypt (against a dummy hash for unknown emails) so timing reveals nothing.
    password_hash = admin.password_hash if admin else request.app.state.dummy_password_hash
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
    universities = await session.scalars(select(University).order_by(University.created_at))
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


async def _get_university(session: DBSession, university_id: uuid.UUID) -> University:
    university = await session.get(University, university_id)
    if university is None:
        raise APIError(404, "not_found", "University not found")
    return university


@router.patch("/universities/{university_id}", response_model=UniversityResponse)
async def update_university(
    university_id: uuid.UUID,
    body: UniversityUpdateRequest,
    _admin: PlatformAdminUser,
    session: DBSession,
) -> UniversityResponse:
    university = await _get_university(session, university_id)
    if body.timezone is not None:
        university.timezone = body.timezone
    if body.is_active is not None:
        university.is_active = body.is_active
    await session.commit()
    await session.refresh(university)
    return UniversityResponse.model_validate(university)


@router.post("/universities/{university_id}/sync", response_model=SyncResultResponse)
async def sync_university(
    university_id: uuid.UUID, _admin: PlatformAdminUser, session: DBSession, sync_service: Sync
) -> SyncResultResponse:
    await _get_university(session, university_id)
    result = await sync_service.sync(university_id)
    raise_for_failed_sync(result)
    return SyncResultResponse.from_result(result)
