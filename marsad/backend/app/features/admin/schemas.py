import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.core.enums import SyncStatus
from app.core.schemas import APIModel, SyncResultResponse
from app.features.admin.tenants import is_valid_timezone


def _check_timezone(value: str) -> str:
    if not is_valid_timezone(value):
        raise ValueError("must be an IANA timezone name, e.g. Asia/Beirut")
    return value


class AdminLoginRequest(APIModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class AdminTokenResponse(APIModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class UniversityCreateRequest(APIModel):
    sis_university_id: str = Field(min_length=1, max_length=64)
    timezone: str

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str) -> str:
        return _check_timezone(value)


class UniversityUpdateRequest(APIModel):
    timezone: str | None = None
    is_active: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str | None) -> str | None:
        return None if value is None else _check_timezone(value)

    @model_validator(mode="after")
    def _not_empty(self) -> "UniversityUpdateRequest":
        if self.timezone is None and self.is_active is None:
            raise ValueError("Provide at least one field to update")
        return self


class UniversityResponse(APIModel):
    id: uuid.UUID
    sis_university_id: str
    name: str | None
    timezone: str
    is_active: bool
    created_at: datetime
    last_sync_attempt_at: datetime | None
    last_synced_at: datetime | None
    last_sync_status: SyncStatus | None
    last_sync_error: str | None


class OnboardResponse(APIModel):
    university: UniversityResponse
    sync: SyncResultResponse
