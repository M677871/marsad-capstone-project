"""Exam proctoring's rules. Callers reach the lifecycle and events through `exam_service`.

Loaded on first use (core/surface.py). `live_proctoring_service` uses the clips sub-feature, and
the clips use `exam_service`; importing every module here would close that loop.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.proctoring.services import event_review_service as event_review_service
    from app.features.proctoring.services import exam_absence_service as exam_absence_service
    from app.features.proctoring.services import exam_lifecycle_service as exam_lifecycle_service
    from app.features.proctoring.services import exam_service as exam_service
    from app.features.proctoring.services import live_exam_registry as live_exam_registry
    from app.features.proctoring.services import live_proctoring_service as live_proctoring_service

__all__ = [
    "event_review_service",
    "exam_absence_service",
    "exam_lifecycle_service",
    "exam_service",
    "live_exam_registry",
    "live_proctoring_service",
]

__getattr__ = lazy_exports(globals(), {name: f"{__name__}.{name}" for name in __all__})
