"""Biometric enrollment (spec §4.3): a student's face, one face one identity, verification.

What other code may use: the router, the roster search live recognition runs
(`best_per_student`), the twin rule (`guard_confirmed_twins`), the two-photo agreement rule
(`guard_photo_agreement`) and the stale-enrollment count.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.enrollment.repositories.embedding_repository import (
        best_per_student as best_per_student,
    )
    from app.features.enrollment.repositories.embedding_repository import (
        stale_enrollments as stale_enrollments,
    )
    from app.features.enrollment.routes import router as router
    from app.features.enrollment.services.agreement_service import (
        guard_photo_agreement as guard_photo_agreement,
    )
    from app.features.enrollment.services.recognition_service import (
        guard_confirmed_twins as guard_confirmed_twins,
    )

__all__ = [
    "best_per_student",
    "guard_confirmed_twins",
    "guard_photo_agreement",
    "router",
    "stale_enrollments",
]

_EMBEDDINGS = "app.features.enrollment.repositories.embedding_repository"
_RECOGNITION = "app.features.enrollment.services.recognition_service"

__getattr__ = lazy_exports(
    globals(),
    {
        "best_per_student": f"{_EMBEDDINGS}:best_per_student",
        "guard_confirmed_twins": f"{_RECOGNITION}:guard_confirmed_twins",
        "guard_photo_agreement": (
            "app.features.enrollment.services.agreement_service:guard_photo_agreement"
        ),
        "router": "app.features.enrollment.routes:router",
        "stale_enrollments": f"{_EMBEDDINGS}:stale_enrollments",
    },
)
