"""The one-page login (POST /api/auth/login; added 2026-11-07, docs/ARCHITECTURE.md §3.2a).

One form for every user. A local Platform Admin is checked first, and only locally: an admin's
password never leaves Mrsad. Anyone else is signed in at the SIS, server to server, through
`SISLoginClient`; the SIS's token is checked with the unchanged `verify_sis_token` and handed back
exactly as the old redirect handed it to the browser. Tenant and profile checks stay where they
were, in `/api/me`.

- **No enumeration.** Every refusal (wrong password, unknown account, an identifier or password
  no account can have, an inactive account) is the same 401, after the same local work (one bcrypt
  check) and no sooner than LOGIN_FAILURE_MIN_SECONDS after the request arrived.
- **Brute force.** Two failure limiters, per identifier and per client address, count every
  attempt as it arrives; a success gives its attempt back. Over either limit: 429.
- **The password** stays a `SecretStr` up to the one place it is unwrapped (the bcrypt check, or
  the single SIS request) and is never logged, stored, or put in an exception or an error body.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.auth import FailureRateLimiter, issue_admin_token, verify_password, verify_sis_token
from app.core.config import Settings
from app.core.errors import APIError
from app.core.sis_client import (
    SISClient,
    SISError,
    SISLoginClient,
    SISResponseError,
    SISUnavailableError,
)
from app.features.identity.repositories import platform_admin_lookup
from app.features.identity.validators import normalise_identifier, password_acceptable

#: The one answer to every authentication failure.
INVALID_CODE = "invalid_credentials"
INVALID_MESSAGE = "Incorrect username, email or password."
#: The SIS's refusals: wrong credentials, a malformed email, an inactive account.
SIS_REFUSALS = frozenset({400, 401, 403})


@dataclass(frozen=True)
class LoginLimiters:
    """The login's two failure limiters, built once in `create_app` (in-process: single worker)."""

    identifier: FailureRateLimiter
    client: FailureRateLimiter


@dataclass(frozen=True)
class LoginResult:
    kind: Literal["sis", "admin"]
    token: str
    expires_in: int


class _RefusedError(Exception):
    """An authentication failure, answered with the one generic 401."""


async def log_in(
    session: AsyncSession,
    *,
    identifier: str,
    password: SecretStr,
    client: str,
    limiters: LoginLimiters,
    sis_login: SISLoginClient,
    sis_client: SISClient,
    settings: Settings,
    dummy_hash: str,
    now: datetime,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> LoginResult:
    started = clock()
    email = normalise_identifier(identifier)
    # Counted as they arrive, both before any password is checked (D-SEC-1).
    if not limiters.client.admit(client) or (
        email is not None and not limiters.identifier.admit(email)
    ):
        raise APIError(
            429,
            "too_many_attempts",
            "Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(settings.login_window_seconds)},
        )
    try:
        result = await _authenticate(
            session,
            email,
            password,
            sis_login=sis_login,
            sis_client=sis_client,
            settings=settings,
            dummy_hash=dummy_hash,
            now=now,
        )
    except _RefusedError:
        await sleep(max(0.0, settings.login_failure_min_seconds - (clock() - started)))
        raise APIError(401, INVALID_CODE, INVALID_MESSAGE) from None
    except APIError:
        # The SIS could not answer: not the user's failure, so the attempt is given back.
        _give_back(limiters, email, client)
        raise
    # Signed in: the account's count starts again (as the admin login's does); the address only
    # gets this attempt back, since a whole classroom can share it.
    limiters.client.release(client)
    if email is not None:
        limiters.identifier.reset(email)
    return result


def _give_back(limiters: LoginLimiters, email: str | None, client: str) -> None:
    limiters.client.release(client)
    if email is not None:
        limiters.identifier.release(email)


async def _authenticate(
    session: AsyncSession,
    email: str | None,
    password: SecretStr,
    *,
    sis_login: SISLoginClient,
    sis_client: SISClient,
    settings: Settings,
    dummy_hash: str,
    now: datetime,
) -> LoginResult:
    if email is None or not password_acceptable(password.get_secret_value()):
        await run_in_threadpool(verify_password, "timing-equaliser", dummy_hash)
        raise _RefusedError

    admin = await platform_admin_lookup.by_email(session, email)
    if admin is not None:
        # Local only: an admin's password is never forwarded to the SIS.
        if not await run_in_threadpool(
            verify_password, password.get_secret_value(), admin.password_hash
        ):
            raise _RefusedError
        admin.last_login_at = now
        await session.commit()
        token = issue_admin_token(
            admin.id,
            secret=settings.admin_jwt_secret.get_secret_value(),
            ttl_seconds=settings.admin_jwt_ttl_seconds,
        )
        return LoginResult("admin", token, settings.admin_jwt_ttl_seconds)

    # The same local work an admin check costs, so the branch taken cannot be timed.
    await run_in_threadpool(verify_password, password.get_secret_value(), dummy_hash)
    try:
        token = await sis_login.login(email, password)
    except SISResponseError as error:
        if error.status_code in SIS_REFUSALS:
            raise _RefusedError from None
        raise APIError(502, "sis_error", "The SIS could not sign you in") from None
    except SISUnavailableError:
        raise APIError(503, "sis_unavailable", "The SIS is unreachable") from None
    except SISError:
        raise APIError(502, "sis_error", "The SIS could not sign you in") from None

    try:
        claims = await verify_sis_token(
            token, sis_client, issuer=settings.sis_jwt_issuer, audience=settings.sis_jwt_audience
        )
    except APIError as error:
        if error.status_code == 503:
            raise
        raise APIError(
            502, "sis_token_rejected", "The SIS issued a token Mrsad could not verify"
        ) from None
    return LoginResult("sis", token, max(0, int((claims.expires_at - now).total_seconds())))
