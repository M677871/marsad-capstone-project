"""Response shapes shared by more than one feature (docs/ARCHITECTURE_REFACTOR.md, Amendment 2).

The API base model and the sync result (moved whole from `app/schemas/common.py`), and the
summaries of reference data that several features' responses embed.
"""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.enums import SyncStatus
from app.core.errors import APIError
from app.core.reference.sync import SyncResult


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UniversitySummary(APIModel):
    id: uuid.UUID
    sis_university_id: str
    name: str | None
    timezone: str


class SyncCounts(APIModel):
    created: int
    updated: int
    removed: int


class SyncResultResponse(APIModel):
    status: SyncStatus
    started_at: datetime
    finished_at: datetime
    counts: dict[str, SyncCounts]
    error: str | None
    error_kind: Literal["sis_unavailable", "sis_error", "sis_contract_error"] | None

    @classmethod
    def from_result(cls, result: SyncResult) -> "SyncResultResponse":
        return cls(
            status=result.status,
            started_at=result.started_at,
            finished_at=result.finished_at,
            counts={name: SyncCounts.model_validate(c) for name, c in result.counts.items()},
            error=result.error,
            error_kind=result.error_kind,
        )


def raise_for_failed_sync(result: SyncResult) -> None:
    """A failed sync surfaces loudly as 502, with the full result in `details`."""
    if result.status is SyncStatus.FAILED:
        raise APIError(
            502,
            result.error_kind or "sis_error",
            f"Sync with the SIS failed: {result.error}",
            details=SyncResultResponse.from_result(result).model_dump(mode="json"),
        )


# -- Reference-data summaries embedded by several features' responses -------------------------


class CourseSummary(APIModel):
    id: uuid.UUID
    sis_course_id: str
    course_code: str
    course_name: str


class SemesterSummary(APIModel):
    id: uuid.UUID
    name: str
    start_date: date
    end_date: date


class InstructorSummary(APIModel):
    id: uuid.UUID
    name: str


class SessionCourse(APIModel):
    id: uuid.UUID
    course_code: str
    course_name: str


class SessionSectionResponse(APIModel):
    id: uuid.UUID
    section_name: str
    room: str | None
