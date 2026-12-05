from datetime import datetime
from typing import Literal

from app.features.reference import SyncResult, SyncStatus
from app.shared.dto import APIModel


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
