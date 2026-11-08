"""The SIS login, called server to server (2026-11-07; docs/ARCHITECTURE.md §3.2a).

Part of `app/core/sis_client`, the only code that talks to the SIS (root CLAUDE.md, invariant 1).
It lives beside `client.py` rather than in it so that file, which holds the one SIS write (the
drop), stays byte-for-byte as it was. It calls the same documented endpoint the SIS's own hosted
login page calls (spec §3.4, `POST /auth/login` with email and password) and gets back the same
RS256 token, with the same claims and audiences.

The password is forwarded exactly once and never kept: it arrives as a `SecretStr`, is unwrapped
only to build this one request body, and no exception raised here carries the request, its body
or the SIS's answer (`from None` drops the transport error, whose request holds the body).
"""

from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

from app.core.sis_client.client import (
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
        """The SIS token for these credentials.

        Raises `SISResponseError` when the SIS refuses (its status and error code; the caller
        turns every refusal into one generic answer), `SISUnavailableError` when it cannot be
        reached, times out or fails, `SISContractError` when it answers in an unexpected shape.
        """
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
            # The SIS's own message is not passed on: the caller answers with one generic message.
            raise SISResponseError(response.status_code, code, "the SIS refused the login")
        try:
            return _LoginResponse.model_validate(response.json()).token
        except (ValueError, ValidationError):
            raise SISContractError(f"Unexpected SIS response for POST {LOGIN_PATH}") from None
