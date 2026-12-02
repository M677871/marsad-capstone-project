from fastapi import Request

from app.features.auth.services.login_service import LoginLimiters
from app.features.sis import SISLoginClient
from app.shared.rate_limit import FailureRateLimiter


def get_login_limiters(request: Request) -> LoginLimiters:
    limiters: LoginLimiters = request.app.state.login_limiters
    return limiters


def get_sis_login_client(request: Request) -> SISLoginClient:
    client: SISLoginClient = request.app.state.sis_login_client
    return client


def get_dummy_password_hash(request: Request) -> str:
    """The hash checked when no local admin matches, so every login costs one bcrypt check."""
    dummy: str = request.app.state.dummy_password_hash
    return dummy


def get_admin_login_limiter(request: Request) -> FailureRateLimiter:
    limiter: FailureRateLimiter = request.app.state.admin_login_limiter
    return limiter
