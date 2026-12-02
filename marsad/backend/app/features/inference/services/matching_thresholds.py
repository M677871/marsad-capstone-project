from __future__ import annotations

from typing import TYPE_CHECKING

from mrsad_ml import Thresholds

if TYPE_CHECKING:
    from app.shared.config import Settings


def thresholds_from(settings: Settings) -> Thresholds:
    return Thresholds(
        accept=settings.match_accept,
        review=settings.match_review,
        margin=settings.match_margin,
    )
