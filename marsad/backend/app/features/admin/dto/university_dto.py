"""Onboarding, listing and updating universities (tenants)."""

import uuid
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.core.dto import APIModel, SyncResultResponse
from app.core.enums import SyncStatus
from app.features.admin.validators import check_timezone, require_an_update


class UniversityCreateRequest(APIModel):
    sis_university_id: str = Field(min_length=1, max_length=64)
    timezone: str

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str) -> str:
        return check_timezone(value)


class UniversityUpdateRequest(APIModel):
    timezone: str | None = None
    is_active: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str | None) -> str | None:
        return None if value is None else check_timezone(value)

    @model_validator(mode="after")
    def _not_empty(self) -> "UniversityUpdateRequest":
        require_an_update(self.timezone, self.is_active)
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
