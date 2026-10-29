"""Settings group: CORS."""

from typing import Annotated
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode

from app.core.config.constants import DEFAULT_CORS_ORIGINS


class CORSSettings(BaseSettings):
    """Browser origins allowed to call the API and open its WebSockets."""

    # Browser origins allowed to call the API and open its WebSockets (comma-separated in the
    # environment). Exact origins only: see _exact_origins.
    cors_origins: Annotated[list[str], NoDecode] = DEFAULT_CORS_ORIGINS

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _exact_origins(cls, value: list[str]) -> list[str]:
        """Each entry must be exactly `scheme://host[:port]`.

        Two mistakes are easy to make here and both fail silently. `*` makes Starlette allow
        every origin — the opposite of an allowlist. A trailing slash or a path
        (`http://localhost:5174/`) never equals a browser's Origin header, so the real UI would
        be refused with nothing but a CORS error in its console. Better to refuse to start.
        """
        for origin in value:
            if origin == "*":
                raise ValueError("CORS_ORIGINS must list exact origins, not '*'")
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    f"CORS_ORIGINS entry {origin!r} must be exactly scheme://host[:port], "
                    "with no path or trailing slash"
                )
        return value
