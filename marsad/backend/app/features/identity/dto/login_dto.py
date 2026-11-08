"""The one-page login's request and answer (POST /api/auth/login, added 2026-11-07)."""

from typing import Literal

from pydantic import BaseModel, Field, SecretStr

#: Caps far above any real value, so a request cannot make the server hash or forward megabytes.
#: Anything longer than a real identifier or password but under these caps gets the generic 401.
IDENTIFIER_FIELD_MAX = 1024
PASSWORD_FIELD_MAX = 1024


class LoginRequest(BaseModel):
    """What the login form sends. The password is a `SecretStr`: it never appears in a repr, a
    log line or an error body, and it is unwrapped only to check it or forward it once."""

    identifier: str = Field(max_length=IDENTIFIER_FIELD_MAX)
    password: SecretStr = Field(max_length=PASSWORD_FIELD_MAX)


class LoginResponse(BaseModel):
    """The token, and which kind it is: the browser keeps it exactly as before."""

    kind: Literal["sis", "admin"]
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - the OAuth token type, not a secret
    expires_in: int
