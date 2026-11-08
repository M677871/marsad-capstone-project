"""The least-squares similarity transform (Umeyama, no reflection) that puts one set of points on
another: rotation, uniform scale and shift, as a 2x3 matrix. Five-point alignment uses it to put a
face's landmarks on a template.
"""

from __future__ import annotations

import numpy as np


def similarity_transform(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    """The 2x3 matrix of the least-squares similarity mapping `source` points onto `target`."""
    mean_s, mean_t = source.mean(axis=0), target.mean(axis=0)
    s, t = source - mean_s, target - mean_t
    covariance = t.T @ s / len(source)
    u, singular, vt = np.linalg.svd(covariance)
    d = np.ones(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:  # no reflections
        d[-1] = -1
    rotation = u @ np.diag(d) @ vt
    scale = (singular * d).sum() / s.var(axis=0).sum()
    translation = mean_t - scale * rotation @ mean_s
    return np.hstack([scale * rotation, translation[:, None]])
