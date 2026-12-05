from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.identity.routes import router as router
    from app.features.identity.services.branding_service import BrandingService as BrandingService

__all__ = [
    "BrandingService",
    "router",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "BrandingService": "app.features.identity.services.branding_service:BrandingService",
        "router": "app.features.identity.routes:router",
    },
)
