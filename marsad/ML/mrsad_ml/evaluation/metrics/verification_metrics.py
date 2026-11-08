"""Verification: every genuine pair against every impostor pair; TAR at fixed FARs, the EER, and
what the platform's two thresholds mean on the data.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np


def _pair_scores(
    vectors: np.ndarray, mask: np.ndarray, identities: Sequence[str], enrollable: Sequence[bool]
) -> tuple[np.ndarray, np.ndarray]:
    index = np.flatnonzero(mask)
    names = np.asarray(identities)[index]
    people = np.asarray(enrollable)[index]
    matrix = vectors[index] @ vectors[index].T
    upper = np.triu_indices(len(index), k=1)
    scores = matrix[upper]
    same = names[upper[0]] == names[upper[1]]
    # Genuine pairs come from the people (strangers have one photo each, so none of their own).
    genuine = scores[same & people[upper[0]]]
    impostor = scores[~same]
    return genuine.astype(np.float64), impostor.astype(np.float64)


def _tar_at_far(
    genuine: np.ndarray, impostor_sorted: np.ndarray, far: float
) -> tuple[float, float]:
    """The lowest threshold whose false-accept rate is at most `far`, and the TAR there."""
    allowed = math.floor(far * impostor_sorted.size)
    # Scores strictly above the threshold are accepts; pick it so `allowed` impostors exceed it.
    threshold = float(impostor_sorted[-allowed - 1]) if allowed < impostor_sorted.size else -1.0
    return float(np.mean(genuine > threshold)), threshold


def _eer(genuine: np.ndarray, impostor: np.ndarray) -> tuple[float, float]:
    low, high = -1.0, 1.0
    for _ in range(60):
        middle = (low + high) / 2
        far = float(np.mean(impostor >= middle))
        frr = float(np.mean(genuine < middle))
        if far > frr:
            low = middle
        else:
            high = middle
    threshold = (low + high) / 2
    return (
        float(np.mean(impostor >= threshold)) + float(np.mean(genuine < threshold))
    ) / 2, threshold


def verification(
    vectors: np.ndarray,
    mask: np.ndarray,
    identities: Sequence[str],
    enrollable: Sequence[bool],
    *,
    accept: float,
    review: float,
) -> dict[str, float | int]:
    genuine, impostor = _pair_scores(vectors, mask, identities, enrollable)
    ordered = np.sort(impostor)
    tar_01, t_01 = _tar_at_far(genuine, ordered, 0.001)
    tar_1, t_1 = _tar_at_far(genuine, ordered, 0.01)
    tar_001, t_001 = _tar_at_far(genuine, ordered, 0.0001)
    eer, t_eer = _eer(genuine, impostor)
    return {
        "genuine_pairs": int(genuine.size),
        "impostor_pairs": int(impostor.size),
        "tar_at_far_0_01pct": tar_001,
        "threshold_at_far_0_01pct": t_001,
        "tar_at_far_0_1pct": tar_01,
        "threshold_at_far_0_1pct": t_01,
        "tar_at_far_1pct": tar_1,
        "threshold_at_far_1pct": t_1,
        "eer": eer,
        "eer_threshold": t_eer,
        "genuine_mean": float(genuine.mean()),
        "impostor_mean": float(impostor.mean()),
        # What the platform's own thresholds mean on this data.
        "tar_at_accept": float(np.mean(genuine >= accept)),
        "far_at_accept": float(np.mean(impostor >= accept)),
        "tar_at_review": float(np.mean(genuine >= review)),
        "far_at_review": float(np.mean(impostor >= review)),
    }
