"""Authentication: who is calling. SIS RS256 tokens for university users, HS256 tokens for
the Platform Admin, and the first-message authentication of WebSockets. Each guard accepts
only its own kind of token (401 for anything else). FastAPI dependencies, not ASGI middleware,
so every route keeps its own rule and its OpenAPI security scheme."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

import jwt
from fastapi import Depends, WebSocket
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.admin import PlatformAdmin
from app.features.reference import (
    Instructor,
    Student,
    StudentStatus,
    Sync,
    SyncService,
    University,
)
from app.features.sis import SIS, SISClient, SISContractError, SISUnavailableError
from app.shared.config import Settings
from app.shared.dependencies import AppSettings, DBSession
from app.shared.errors import APIError
from app.shared.websocket import RefusedError


class Role(StrEnum):
    DIRECTOR = "director"
    INSTRUCTOR = "instructor"
    STUDENT = "student"


SIS_TOKEN_ALGORITHM = "RS256"


ADMIN_TOKEN_ALGORITHM = "HS256"


ADMIN_TOKEN_ISSUER = "mrsad"


ADMIN_TOKEN_AUDIENCE = "mrsad-platform-admin"


ADMIN_TOKEN_SCOPE = "platform_admin"


_WWW_AUTHENTICATE = {"WWW-Authenticate": "Bearer"}


def _unauthorized(code: str, message: str) -> APIError:
    return APIError(401, code, message, headers=_WWW_AUTHENTICATE)


class _SISClaimsModel(BaseModel):
    sub: str
    user_id: str
    role: Literal["director", "instructor", "student"]
    university_id: str
    exp: int

    @model_validator(mode="after")
    def _subject_matches_user(self) -> "_SISClaimsModel":
        if self.sub != self.user_id:
            raise ValueError("sub and user_id differ")
        return self


@dataclass(frozen=True)
class SISClaims:
    user_id: str
    role: Role
    university_id: str
    expires_at: datetime


def _decode_sis(token: str, public_key: str, issuer: str, audience: str) -> dict[str, Any]:
    payload: dict[str, Any] = jwt.decode(
        token,
        key=public_key,
        algorithms=[SIS_TOKEN_ALGORITHM],
        issuer=issuer,
        audience=audience,
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
    )
    return payload


async def verify_sis_token(
    token: str, sis_client: SISClient, *, issuer: str, audience: str
) -> SISClaims:
    invalid = _unauthorized("invalid_token", "Invalid SIS session token")
    try:
        if jwt.get_unverified_header(token).get("alg") != SIS_TOKEN_ALGORITHM:
            raise invalid
    except jwt.InvalidTokenError as exc:
        raise invalid from exc

    try:
        public_key = await sis_client.get_public_key()
    except (SISUnavailableError, SISContractError) as exc:
        raise APIError(
            503, "sis_unavailable", "Cannot verify your session: the SIS is unreachable"
        ) from exc

    try:
        try:
            payload = _decode_sis(token, public_key, issuer, audience)
        except jwt.InvalidSignatureError:
            refreshed = await sis_client.get_public_key(force_refresh=True)
            if refreshed == public_key:
                raise
            payload = _decode_sis(token, refreshed, issuer, audience)
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("token_expired", "Your SIS session has expired") from exc
    except (jwt.InvalidTokenError, SISUnavailableError, SISContractError) as exc:
        raise invalid from exc

    try:
        claims = _SISClaimsModel.model_validate(payload)
    except ValidationError as exc:
        raise invalid from exc
    return SISClaims(
        user_id=claims.user_id,
        role=Role(claims.role),
        university_id=claims.university_id,
        expires_at=datetime.fromtimestamp(claims.exp, UTC),
    )


@dataclass(frozen=True)
class AdminTokenClaims:
    admin_id: uuid.UUID
    issued_at: datetime


def verify_admin_token(token: str, *, secret: str) -> uuid.UUID:
    return verify_admin_token_claims(token, secret=secret).admin_id


def verify_admin_token_claims(token: str, *, secret: str) -> AdminTokenClaims:
    invalid = _unauthorized("invalid_token", "Invalid Platform Admin session token")
    try:
        payload = jwt.decode(
            token,
            key=secret,
            algorithms=[ADMIN_TOKEN_ALGORITHM],
            issuer=ADMIN_TOKEN_ISSUER,
            audience=ADMIN_TOKEN_AUDIENCE,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("token_expired", "Your admin session has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise invalid from exc
    if payload.get("scope") != ADMIN_TOKEN_SCOPE:
        raise invalid
    try:
        return AdminTokenClaims(
            admin_id=uuid.UUID(str(payload["sub"])),
            issued_at=datetime.fromtimestamp(int(payload["iat"]), UTC),
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise invalid from exc


@dataclass(frozen=True)
class Principal:
    token: str
    claims: SISClaims
    university: University
    student: Student | None = None
    instructor: Instructor | None = None

    @property
    def role(self) -> Role:
        return self.claims.role

    @property
    def sis_user_id(self) -> str:
        """The SIS user id from the VERIFIED token — what audit columns record as the actor."""
        return self.claims.user_id


async def _find_profile(
    session: AsyncSession, claims: SISClaims, university_id: uuid.UUID
) -> Student | Instructor | None:
    if claims.role is Role.STUDENT:
        student: Student | None = await session.scalar(
            select(Student).where(
                Student.university_id == university_id, Student.sis_user_id == claims.user_id
            )
        )
        return student
    instructor: Instructor | None = await session.scalar(
        select(Instructor).where(
            Instructor.university_id == university_id, Instructor.sis_user_id == claims.user_id
        )
    )
    return instructor


async def resolve_principal(
    session: AsyncSession, sync_service: SyncService, token: str, claims: SISClaims
) -> Principal:
    university = await session.scalar(
        select(University).where(University.sis_university_id == claims.university_id)
    )
    if university is None or not university.is_active:
        raise APIError(
            403, "university_not_onboarded", "Your university is not onboarded to Marsad"
        )

    if claims.role is Role.DIRECTOR:
        return Principal(token=token, claims=claims, university=university)

    profile = await _find_profile(session, claims, university.id)
    if profile is None:
        await sync_service.lazy_sync(university.id)
        profile = await _find_profile(session, claims, university.id)
    if profile is None:
        raise APIError(
            403,
            "profile_not_found",
            "Your SIS account is not in Marsad's synced data yet. Ask your director to sync the "
            "university, then try again.",
        )

    if isinstance(profile, Student):
        if profile.status is not StudentStatus.ACTIVE:
            raise APIError(403, "account_inactive", "This student account is inactive")
        return Principal(token=token, claims=claims, university=university, student=profile)
    return Principal(token=token, claims=claims, university=university, instructor=profile)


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


logger = logging.getLogger("app.ws")


AUTH_TIMEOUT_SECONDS = 15.0


async def _authenticate(
    websocket: WebSocket, session: AsyncSession, message: Any | None = None
) -> Principal:
    if message is None:
        try:
            message = await websocket.receive_json()
        except (ValueError, TypeError) as exc:
            raise RefusedError("bad_auth", "The first message must be JSON") from exc
    if not isinstance(message, dict) or message.get("type") != "auth":
        raise RefusedError("bad_auth", "The first message must be {type: 'auth', token: ...}")

    token = message.get("token")
    if not isinstance(token, str) or not token:
        raise RefusedError("bad_auth", "A token is required")

    settings: Settings = websocket.app.state.settings
    sis_client: SISClient = websocket.app.state.sis_client
    sync_service: SyncService = websocket.app.state.sync_service
    try:
        claims = await verify_sis_token(
            token,
            sis_client,
            issuer=settings.sis_jwt_issuer,
            audience=settings.sis_jwt_audience,
        )
        return await resolve_principal(session, sync_service, token, claims)
    except APIError as exc:
        raise RefusedError(
            "unauthorized" if exc.status_code == 401 else "forbidden", exc.message
        ) from exc
    except Exception as exc:
        logger.exception("websocket authentication failed unexpectedly")
        raise RefusedError("server_error", "Could not verify the session") from exc
