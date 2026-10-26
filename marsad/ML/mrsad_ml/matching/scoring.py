"""How a student's several enrollment vectors become one score for a face.

A student enrolls with 3-5 photos and the platform stores one vector per photo. The backend's
pgvector search (`app/features/enrollment/recognition.py`, `best_per_student`) scores every
roster student against a face in one query; this module is the same rule in plain numpy, for the
evaluation harness and for the backend test that pins the two together.

* `"max"`: the student's best photo, so one poor capture costs nothing. The platform's rule
  until 2026-10-14.
* `"mean"`: the average of the photos' similarities. Every photo has to agree with the face, so
  a face that happens to resemble one photo of a student is not enough.
* `"centroid"`: the similarity to the normalised average of the photos' vectors.

What each measured is in docs/ML_PIPELINE.md, experiment R-COMBINE. The choice is
`MatchingConfig.combine` (the backend's `MATCH_COMBINE`).
"""

from __future__ import annotations

import numpy as np

from mrsad_ml.config import Combine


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
