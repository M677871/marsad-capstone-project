from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

from app.features.sis.exceptions.sis_errors import (
    SISContractError,
    SISResponseError,
    SISUnavailableError,
)

LOGIN_PATH = "/auth/login"


class _LoginResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    token: str


class SISLoginClient:
    """Signs a university user in at the SIS and returns the SIS's token, unread."""

    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout_seconds,
            transport=transport,
            headers={"Accept": "application/json"},
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def login(self, email: str, password: SecretStr) -> str:
        """The SIS token for these credentials."""
        try:
            response = await self._http.post(
                LOGIN_PATH, json={"email": email, "password": password.get_secret_value()}
            )
        except httpx.TimeoutException:
            raise SISUnavailableError(f"SIS request timed out: POST {LOGIN_PATH}") from None
        except httpx.TransportError:
            raise SISUnavailableError(f"SIS is unreachable: POST {LOGIN_PATH}") from None

        if response.status_code >= 500:
            raise SISUnavailableError(f"SIS failed with {response.status_code}: POST {LOGIN_PATH}")
        if response.status_code >= 400:
            code = "sis_error"
            try:
                error: Any = response.json()["error"]
                code = str(error["code"])
            except (ValueError, KeyError, TypeError):
                pass
            raise SISResponseError(response.status_code, code, "the SIS refused the login")
        try:
            return _LoginResponse.model_validate(response.json()).token
        except (ValueError, ValidationError):
            raise SISContractError(f"Unexpected SIS response for POST {LOGIN_PATH}") from None
