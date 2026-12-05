from __future__ import annotations

from typing import TYPE_CHECKING

from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.enrollment.validators.photo_validators import PhotoProblem


class EnrollmentError(APIError):
    """A refusal the director can act on: which photo, and what was wrong with it."""

    def __init__(self, code: str, message: str, problems: list[PhotoProblem] | None = None) -> None:
        details = (
            {"photos": [{"index": p.index, "code": p.code, "message": p.message} for p in problems]}
            if problems
            else None
        )
        super().__init__(422, code, message, details=details)
