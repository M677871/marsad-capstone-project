"""Settings group: the one-page login (POST /api/auth/login), its brute-force limits and timing."""

from pydantic import Field
from pydantic_settings import BaseSettings


class LoginSettings(BaseSettings):
    """The one-page login's protections (added 2026-11-07; docs/ARCHITECTURE.md §3.2a).

    Mrsad now stands in front of the SIS login, which has no rate limit of its own, so these
    limits are what stands between a password list and the SIS. Both count attempts as they
    arrive (a parallel burst cannot slip past), and a successful login gives its attempt back.
    """

    # Attempts allowed per identifier (the normalised email) inside the window, then 429.
    login_max_failures_per_identifier: int = Field(default=5, ge=1)
    # Attempts allowed per client address inside the window. Higher than per identifier, because
    # a whole classroom can reach the API from one address behind the university's NAT.
    login_max_failures_per_client: int = Field(default=30, ge=1)
    login_window_seconds: int = Field(default=900, ge=1)
    # A failed login answers no sooner than this many seconds after it arrived, so a local admin,
    # a SIS user and an unknown identifier all take the same time to fail.
    login_failure_min_seconds: float = Field(default=1.0, ge=0.0, le=10.0)
