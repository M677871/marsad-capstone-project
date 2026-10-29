"""The result of a sync with the SIS, as several features return it."""

from datetime import datetime
from typing import Literal

from app.core.dto.common_dto import APIModel
from app.core.enums import SyncStatus
from app.core.errors import APIError
from app.core.reference.services.sync import SyncResult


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
