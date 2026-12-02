from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.features.auth.repositories import platform_admin_lookup
from app.features.auth.services.password_service import verify_password
from app.features.auth.services.token_service import issue_admin_token
from app.features.auth.validators import require_admitted, verified_admin
from app.shared.config import Settings
from app.shared.rate_limit import FailureRateLimiter


async def log_in_admin(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    client: str,
    limiter: FailureRateLimiter,
    settings: Settings,
    dummy_hash: str,
    now: datetime,
) -> str:
    """The Platform Admin's token; the password is checked locally and never sent to the SIS."""
    email = email.strip().lower()
    limiter_key = f"{client}|{email}"
    require_admitted(limiter.admit(limiter_key), settings.admin_login_window_seconds)

    found = await platform_admin_lookup.by_email(session, email)
    password_hash = found.password_hash if found else dummy_hash
    valid = await run_in_threadpool(verify_password, password, password_hash)
    admin = verified_admin(found, valid)

    limiter.reset(limiter_key)
    admin.last_login_at = now
    await session.commit()
    return issue_admin_token(
        admin.id,
        secret=settings.admin_jwt_secret.get_secret_value(),
        ttl_seconds=settings.admin_jwt_ttl_seconds,
        now=now,
    )
