from typing import TYPE_CHECKING

from app.shared.surface import lazy_exports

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
