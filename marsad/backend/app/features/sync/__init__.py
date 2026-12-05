from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.sync.dto.sync_dto import SyncCounts as SyncCounts
    from app.features.sync.dto.sync_dto import SyncResultResponse as SyncResultResponse
    from app.features.sync.routes import router as router
    from app.features.sync.validators.sync_validators import (
        raise_for_failed_sync as raise_for_failed_sync,
    )

__all__ = [
    "SyncCounts",
    "SyncResultResponse",
    "raise_for_failed_sync",
    "router",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "SyncCounts": "app.features.sync.dto.sync_dto:SyncCounts",
        "SyncResultResponse": "app.features.sync.dto.sync_dto:SyncResultResponse",
        "raise_for_failed_sync": (
            "app.features.sync.validators.sync_validators:raise_for_failed_sync"
        ),
        "router": "app.features.sync.routes:router",
    },
)
