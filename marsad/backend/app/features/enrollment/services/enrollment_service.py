from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from mrsad_ml import QUALITY_ADVICE
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.enrollment.models import EMBEDDING_DIMENSIONS
from app.features.enrollment.repositories import (
    duplicate_repository,
    face_embedding_repository,
    student_repository,
)
from app.features.enrollment.services import duplicate_service
from app.features.enrollment.validators import (
    PhotoProblem,
    found_student_in,
    loaded_model,
    require_consistent,
    require_embedding_size,
    require_enrollment_removed,
    require_photo_count,
    require_usable_photos,
)
from app.features.inference import FaceInference, InferenceUnavailableError, PhotoFaces
from app.features.reference import Student
from app.shared.config import Settings
from app.shared.errors import APIError
from app.shared.middleware.authenticate import Principal


@dataclass(frozen=True)
class EnrollmentResult:
    student_id: uuid.UUID
    photos_accepted: int
    model_version: str
    consistency: float


async def require_enrollable_student(
    session: AsyncSession, principal: Principal, student_id: uuid.UUID
) -> Student:
    """The student must exist and belong to the director's own university."""
    return found_student_in(
        await student_repository.get(session, student_id), principal.university.id
    )


def _check_photos(results: list[PhotoFaces]) -> list[PhotoProblem]:
    problems: list[PhotoProblem] = []
    for index, photo in enumerate(results):
        if photo.error is not None:
            problems.append(PhotoProblem(index, "unreadable_photo", photo.error))
        elif not photo.faces:
            problems.append(
                PhotoProblem(index, "no_face_detected", "No face was detected in this photo")
            )
        elif len(photo.faces) > 1:
            problems.append(
                PhotoProblem(
                    index,
                    "multiple_faces",
                    f"{len(photo.faces)} faces were detected; enrollment needs exactly one",
                )
            )
        elif photo.quality_reasons:
            problems.append(
                PhotoProblem(
                    index,
                    "poor_quality",
                    " ".join(QUALITY_ADVICE[reason] for reason in photo.quality_reasons),
                )
            )
    return problems


def _weakest_pair(vectors: list[tuple[float, ...]]) -> float:
    weakest = 1.0
    for i in range(len(vectors)):
        for j in range(i + 1, len(vectors)):
            similarity = sum(a * b for a, b in zip(vectors[i], vectors[j], strict=True))
            weakest = min(weakest, similarity)
    return weakest


async def enroll_student(
    session: AsyncSession,
    pool: FaceInference,
    settings: Settings,
    *,
    student: Student,
    photos: list[bytes],
    principal: Principal | None = None,
    confirm_possible_match: bool = False,
    confirm_distinct_from: Sequence[uuid.UUID] = (),
    distinct_reason: str | None = None,
) -> EnrollmentResult:
    """Turn a batch of photos into stored embeddings, or refuse the batch and store nothing."""
    require_photo_count(len(photos), settings.enroll_min_photos, settings.enroll_max_photos)

    try:
        results = await pool.embed_photos(photos)
    except InferenceUnavailableError as exc:
        raise APIError(503, "model_unavailable", str(exc)) from exc

    require_usable_photos(_check_photos(results))

    vectors = [photo.faces[0].embedding for photo in results]
    require_embedding_size(vectors, EMBEDDING_DIMENSIONS)

    consistency = _weakest_pair(vectors)
    require_consistent(consistency, settings.enroll_consistency)

    info = loaded_model(pool.model_info)

    hashes = [duplicate_service.photo_sha256(payload) for payload in photos]
    await duplicate_repository.lock_enrollments(session, student.university_id)
    matches = await duplicate_service.find_duplicates(
        session,
        university_id=student.university_id,
        student_id=student.id,
        model_version=info.model_version,
        vectors=vectors,
        hashes=hashes,
        thresholds=duplicate_service.thresholds_from(settings),
    )
    resolution = await duplicate_service.resolve(
        session,
        principal=principal,
        student=student,
        matches=matches,
        confirm_possible_match=confirm_possible_match,
        confirm_distinct_from=confirm_distinct_from,
        distinct_reason=distinct_reason,
    )

    await face_embedding_repository.delete_for_student(session, student.id)
    face_embedding_repository.add_enrollment(
        session,
        student=student,
        vectors=vectors,
        model_version=info.model_version,
        hashes=hashes,
        pairs=resolution.pairs,
        audit=resolution.audit,
    )
    try:
        await face_embedding_repository.flush(session)
    except IntegrityError as exc:
        raise APIError(
            409,
            "duplicate_face",
            "This photo is already enrolled for another student. A photograph can stand for one "
            "student only: use a different photo of this student.",
            details={
                "tier": "same_photo",
                "matches": [],
                "hidden_matches": 0,
                "can_confirm_distinct": False,
                "can_confirm_possible_match": False,
            },
        ) from exc

    await session.commit()
    return EnrollmentResult(
        student_id=student.id,
        photos_accepted=len(vectors),
        model_version=info.model_version,
        consistency=consistency,
    )


async def clear_enrollment(session: AsyncSession, student_id: uuid.UUID) -> None:
    """Remove a student's biometric data (404 when there is none)."""
    require_enrollment_removed(
        await face_embedding_repository.delete_for_student(session, student_id)
    )
    await session.commit()
