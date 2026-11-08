"""Who could be enrolled, the way the platform would enroll them: the first photos showing exactly
one face, refused when any pair disagrees by more than the consistency rule allows.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Enrolled:
    name: str
    student_id: uuid.UUID
    enrollment: tuple[int, ...]
    queries: tuple[int, ...]


@dataclass
class Gallery:
    """Who could be enrolled, and why the others could not."""

    enrolled: list[Enrolled]
    too_few_single_face_photos: int
    refused_inconsistent: int
    no_query_left: int
    skipped_photos_not_single: int
    weakest_pairs: list[float]


def _weakest_pair(rows: np.ndarray) -> float:
    weakest = 1.0
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            weakest = min(weakest, float(rows[i] @ rows[j]))
    return weakest


def build_gallery(
    vectors: np.ndarray,
    mask: np.ndarray,
    identities: Sequence[str],
    enrollable: Sequence[bool],
    single_face: Sequence[bool],
    *,
    photos: int,
    consistency: float,
) -> Gallery:
    """Enroll every person the platform would accept, the way the platform would."""
    by_name: dict[str, list[int]] = {}
    for index, (name, person) in enumerate(zip(identities, enrollable, strict=True)):
        if person:
            by_name.setdefault(name, []).append(index)

    gallery = Gallery([], 0, 0, 0, 0, [])
    for name, indices in by_name.items():
        usable = [i for i in indices if mask[i]]
        enrollment = [i for i in usable if single_face[i]][:photos]
        gallery.skipped_photos_not_single += sum(
            1
            for i in usable[: usable.index(enrollment[-1]) + 1 if enrollment else 0]
            if not single_face[i]
        )
        if len(enrollment) < photos:
            gallery.too_few_single_face_photos += 1
            continue
        weakest = _weakest_pair(vectors[enrollment])
        gallery.weakest_pairs.append(weakest)
        if weakest < consistency:
            gallery.refused_inconsistent += 1
            continue
        queries = tuple(i for i in usable if i not in enrollment)
        if not queries:
            gallery.no_query_left += 1
            continue
        gallery.enrolled.append(
            Enrolled(
                name, uuid.uuid5(uuid.NAMESPACE_URL, f"lfw:{name}"), tuple(enrollment), queries
            )
        )
    return gallery
