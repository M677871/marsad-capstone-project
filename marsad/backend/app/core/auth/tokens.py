"""Token verification for the two — deliberately incompatible — kinds of caller (spec §4.2).

* University-scoped users (director / instructor / student) present an **SIS-issued RS256 JWT**.
  Mrsad verifies it with the SIS public key and never stores their credentials.
* The **Platform Admin** presents a Mrsad-issued HS256 JWT (`iss=mrsad`, scope platform_admin).

Each verifier accepts only its own token type: an admin token can never reach university data
and an SIS token can never reach platform administration.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from pydantic import BaseModel, ValidationError, model_validator

from app.core.enums import Role
from app.core.errors import APIError
from app.core.sis_client import SISClient, SISContractError, SISUnavailableError

SIS_TOKEN_ALGORITHM = "RS256"
ADMIN_TOKEN_ALGORITHM = "HS256"
ADMIN_TOKEN_ISSUER = "mrsad"
ADMIN_TOKEN_AUDIENCE = "mrsad-platform-admin"
ADMIN_TOKEN_SCOPE = "platform_admin"

_WWW_AUTHENTICATE = {"WWW-Authenticate": "Bearer"}


def _unauthorized(code: str, message: str) -> APIError:
    return APIError(401, code, message, headers=_WWW_AUTHENTICATE)


# --------------------------------------------------------------------------------------------
# SIS tokens
# --------------------------------------------------------------------------------------------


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
            # The SIS may have rotated its keypair: refetch once (rate-limited) and retry.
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


# --------------------------------------------------------------------------------------------
# Platform Admin tokens
# --------------------------------------------------------------------------------------------


def issue_admin_token(admin_id: uuid.UUID, *, secret: str, ttl_seconds: int) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(admin_id),
            "iss": ADMIN_TOKEN_ISSUER,
            "aud": ADMIN_TOKEN_AUDIENCE,
            "scope": ADMIN_TOKEN_SCOPE,
            "iat": now,
            "exp": now + timedelta(seconds=ttl_seconds),
        },
        secret,
        algorithm=ADMIN_TOKEN_ALGORITHM,
    )


def verify_admin_token(token: str, *, secret: str) -> uuid.UUID:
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
        return uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise invalid from exc
