from __future__ import annotations

import numpy as np

from mrsad_ml.recognition.config.matching_config import Combine


def student_score(photos: np.ndarray, face: np.ndarray, combine: Combine) -> float:
    """One student's score for one face: `photos` is (n, 512) unit vectors, `face` is (512,)."""
    if combine == "max":
        return float(np.max(photos @ face))
    if combine == "mean":
        return float(np.mean(photos @ face))
    if combine == "centroid":
        centroid = photos.mean(axis=0)
        return float(centroid @ face / np.linalg.norm(centroid))
    raise ValueError(f"unknown combine {combine!r}")
