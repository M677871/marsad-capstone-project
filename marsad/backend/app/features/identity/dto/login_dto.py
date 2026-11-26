from typing import Literal

from pydantic import BaseModel, Field, SecretStr

IDENTIFIER_FIELD_MAX = 1024
PASSWORD_FIELD_MAX = 1024


class LoginRequest(BaseModel):
    """What the login form sends."""

    identifier: str = Field(max_length=IDENTIFIER_FIELD_MAX)
    password: SecretStr = Field(max_length=PASSWORD_FIELD_MAX)


class LoginResponse(BaseModel):
    """The token, and which kind it is: the browser keeps it exactly as before."""

    kind: Literal["sis", "admin"]
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - the OAuth token type, not a secret
    expires_in: int
