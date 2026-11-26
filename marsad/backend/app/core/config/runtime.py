from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings


class RuntimeSettings(BaseSettings):
    """Where the API runs."""

    environment: Literal["development", "test", "production"] = "development"


class TickerSettings(BaseSettings):
    """The background ticker."""

    ticker_interval_seconds: float = Field(default=15.0, ge=0)
