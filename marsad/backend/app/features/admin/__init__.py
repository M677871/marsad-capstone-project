from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.admin.enums.admin_enums import PlatformAccountKind as PlatformAccountKind
    from app.features.admin.models.platform_admin import DISPLAY_NAME_LENGTH as DISPLAY_NAME_LENGTH
    from app.features.admin.models.platform_admin import PlatformAdmin as PlatformAdmin
    from app.features.admin.routes import router as router

__all__ = [
    "DISPLAY_NAME_LENGTH",
    "PlatformAccountKind",
    "PlatformAdmin",
    "router",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "DISPLAY_NAME_LENGTH": "app.features.admin.models.platform_admin:DISPLAY_NAME_LENGTH",
        "PlatformAccountKind": "app.features.admin.enums.admin_enums:PlatformAccountKind",
        "PlatformAdmin": "app.features.admin.models.platform_admin:PlatformAdmin",
        "router": "app.features.admin.routes:router",
    },
)
