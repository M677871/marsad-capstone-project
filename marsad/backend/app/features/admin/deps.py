"""FastAPI dependencies owned by the Platform Admin feature."""

from fastapi import Request

from app.core.rate_limit import FailureRateLimiter


def get_admin_login_limiter(request: Request) -> FailureRateLimiter:
    limiter: FailureRateLimiter = request.app.state.admin_login_limiter
    return limiter
