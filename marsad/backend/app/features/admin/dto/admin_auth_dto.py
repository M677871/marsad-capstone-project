"""The Platform Admin's own login (the one local-account exception)."""

from typing import Literal

from pydantic import Field

from app.core.dto import APIModel


class AdminLoginRequest(APIModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class AdminTokenResponse(APIModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
