"""Settings groups: where and how the API runs."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings


class RuntimeSettings(BaseSettings):
    """Where the API runs."""

    environment: Literal["development", "test", "production"] = "development"


class TickerSettings(BaseSettings):
    """The background ticker."""

    # Background ticker: closes exam grace windows, and ends attendance sessions and exams whose
    # scheduled end has passed. 0 disables it (tests drive the transitions directly).
    ticker_interval_seconds: float = Field(default=15.0, ge=0)
