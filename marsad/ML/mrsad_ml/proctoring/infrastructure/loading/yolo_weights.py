"""Loading the stock YOLO weights (D-ML-4). Ultralytics is imported here, when a detector is built,
never when the package is imported: a lecture never needs it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mrsad_ml.core.errors.ml_errors import ModelUnavailableError


def load_yolo(weights: str | Path) -> Any:
    """The YOLO model for `weights`: a file, or a name Ultralytics knows how to fetch."""
    try:
        from ultralytics import YOLO  # type: ignore[attr-defined]
    except ImportError as exc:  # pragma: no cover - the dependency is pinned
        raise ModelUnavailableError(
            "ultralytics is not installed, so proctoring cannot run"
        ) from exc

    path = Path(weights)
    if path.suffix == ".pt" and not path.is_file() and path.name != str(weights):
        # An explicit path that does not exist is a mistake worth naming; a bare filename
        # like "yolo11n.pt" is a model Ultralytics knows how to fetch.
        raise ModelUnavailableError(f"YOLO weights not found at {path}")
    try:
        return YOLO(str(weights))
    except Exception as exc:
        raise ModelUnavailableError(
            f"could not load YOLO weights {weights!r}: {exc}. "
            "They download once on first use and need network access that time only."
        ) from exc
