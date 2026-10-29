"""The report workspace (spec §4.7 D, extended): Overview, Attendance Matrix, Students, Exams,
Sessions and their exports for one Semester → Course.

What other code may use: the router, which the report routes mount first. Loaded on first use
(core/surface.py).
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.reporting.workspace.routes import router as router

__all__ = ["router"]

__getattr__ = lazy_exports(globals(), {"router": "app.features.reporting.workspace.routes:router"})
