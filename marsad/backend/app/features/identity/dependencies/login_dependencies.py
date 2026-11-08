"""Depends() providers of the one-page login."""

from fastapi import Request

from app.core.sis_client import SISLoginClient
from app.features.identity.services.login_service import LoginLimiters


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
