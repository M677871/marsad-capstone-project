"""The matching thresholds the API applies to a face's scores, from the settings (MATCH_*).

One place builds them for every feature that decides on a face: live attendance, exam arrivals and
the enrollment check. They are the package's `Thresholds` (mrsad_ml); the values are the backend's
settings, whose defaults a test pins to the package's (docs/ML_ARCHITECTURE.md §7). `Settings` is
named for the type checker only, so the inference worker, which imports this package, loads no
settings code.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mrsad_ml import Thresholds

if TYPE_CHECKING:
    from app.core.config import Settings


def thresholds_from(settings: Settings) -> Thresholds:
    return Thresholds(
        accept=settings.match_accept,
        review=settings.match_review,
        margin=settings.match_margin,
    )
