"""FastAPI dependencies owned by the Platform Admin feature."""

from fastapi import Request

from app.core.auth import FailureRateLimiter


def get_admin_login_limiter(request: Request) -> FailureRateLimiter:
    limiter: FailureRateLimiter = request.app.state.admin_login_limiter
    return limiter


def get_dummy_password_hash(request: Request) -> str:
    """The hash an unknown email is checked against, so login timing reveals nothing."""
    dummy: str = request.app.state.dummy_password_hash
    return dummy
