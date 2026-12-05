from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.reporting.workspace.routes import router as router

__all__ = ["router"]

__getattr__ = lazy_exports(globals(), {"router": "app.features.reporting.workspace.routes:router"})
