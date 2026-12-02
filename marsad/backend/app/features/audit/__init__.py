"""The audit trail of human decisions (overrides, drops, enrollment confirmations, retries)."""

from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.audit.models.manual_override_log import ManualOverrideLog as ManualOverrideLog
    from app.features.audit.repositories import override_log_repository as override_log_repository

__all__ = [
    "ManualOverrideLog",
    "override_log_repository",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "override_log_repository": "app.features.audit.repositories.override_log_repository",
        "ManualOverrideLog": "app.features.audit.models.manual_override_log:ManualOverrideLog",
    },
)
