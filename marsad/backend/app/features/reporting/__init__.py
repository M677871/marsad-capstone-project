"""Reports (spec §4.7): four pulled views, a student's own record, and the report workspace.

What other code may use: the router. Loaded on first use (core/surface.py). The report
workspace (Overview, Matrix, Students, Exams, Sessions, exports) is the `workspace`
sub-feature.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.reporting.routes import router as router

__all__ = ["router"]

__getattr__ = lazy_exports(globals(), {"router": "app.features.reporting.routes:router"})
