from app.features.reference import SyncResult, SyncStatus
from app.features.sync.dto.sync_dto import SyncResultResponse
from app.shared.errors import APIError


def raise_for_failed_sync(result: SyncResult) -> None:
    """A failed sync surfaces loudly as 502, with the full result in `details`."""
    if result.status is SyncStatus.FAILED:
        raise APIError(
            502,
            result.error_kind or "sis_error",
            f"Sync with the SIS failed: {result.error}",
            details=SyncResultResponse.from_result(result).model_dump(mode="json"),
        )
