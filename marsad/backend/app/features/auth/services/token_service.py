import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.shared.middleware.authenticate import (
    ADMIN_TOKEN_ALGORITHM,
    ADMIN_TOKEN_AUDIENCE,
    ADMIN_TOKEN_ISSUER,
    ADMIN_TOKEN_SCOPE,
)


def issue_admin_token(
    admin_id: uuid.UUID, *, secret: str, ttl_seconds: int, now: datetime | None = None
) -> str:
    """`now` is the app clock where the caller has one, so a token's issue time and a password
    change are measured on the same clock."""
    now = now or datetime.now(UTC)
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
