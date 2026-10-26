"""Biometric enrollment (spec §4.3, plan §9.1).

The director captures a few photos of a student who is already synced from the SIS. Each photo
must contain **exactly one** face; the photos must agree with each other; and the resulting
512-d vectors are stored against the student with the `model_version` that produced them.

**The photos themselves are never persisted.** They exist as `bytes` for the length of one
request, are passed to the inference pool, and are dropped when it returns. Nothing writes them
to disk, to the database, or to a log line — not even on the error paths, which is why failures
are reported by photo *index* and never by content. This is the whole reason enrollment is
native to Mrsad and absent from the SIS (spec §4.3 and Principle 6).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from mrsad_ml import QUALITY_ADVICE
from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.inference import FaceInference, InferenceUnavailableError, PhotoFaces
from app.core.reference.people import Student
from app.features.enrollment import duplicates
from app.features.enrollment.models import EMBEDDING_DIMENSIONS, FaceEmbedding, FacePhotoHash


@dataclass(frozen=True)
class PhotoProblem:
    """Why one photo was refused. Identified by position — never by its content."""

    index: int
    code: str
    message: str


@dataclass(frozen=True)
class EnrollmentResult:
    student_id: uuid.UUID
    photos_accepted: int
    model_version: str
    #: The weakest pairwise similarity between the accepted photos.
    consistency: float


class EnrollmentError(APIError):
    """A refusal the director can act on: which photo, and what was wrong with it."""

    def __init__(self, code: str, message: str, problems: list[PhotoProblem] | None = None) -> None:
        details = (
            {"photos": [{"index": p.index, "code": p.code, "message": p.message} for p in problems]}
            if problems
            else None
        )
        super().__init__(422, code, message, details=details)


async def enrollment_status(session: AsyncSession, student_id: uuid.UUID) -> tuple[int, str | None]:
    """How many embeddings a student has, and under which model version."""
    row = (
        await session.execute(
            select(func.count(FaceEmbedding.id), func.max(FaceEmbedding.model_version)).where(
                FaceEmbedding.student_id == student_id
            )
        )
    ).one()
    return int(row[0]), row[1]


async def require_enrollable_student(
    session: AsyncSession, principal: Principal, student_id: uuid.UUID
) -> Student:
    """The student must exist and belong to the director's own university.

    A 404 (rather than a 403) for a student in another university: whether that id exists
    elsewhere is not this director's business.
    """
    student = await session.get(Student, student_id)
    if student is None or student.university_id != principal.university.id:
        raise APIError(404, "student_not_found", "No such student in your university")
    return student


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
            # Only with ENROLL_QUALITY_GATE on: the worker judged the face too poor to stand for
            # this student all semester, and says what to change.
            problems.append(
                PhotoProblem(
                    index,
                    "poor_quality",
                    " ".join(QUALITY_ADVICE[reason] for reason in photo.quality_reasons),
                )
            )
    return problems


def _weakest_pair(vectors: list[tuple[float, ...]]) -> float:
    """The lowest similarity between any two photos in the batch.

    Every pair must agree, not the average: an average would let one photo of a different person
    hide behind several good ones. The vectors are unit length, so the dot product is the cosine.
    """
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
    """Turn a batch of photos into stored embeddings, or refuse the batch and store nothing.

    After the batch's own checks, the duplicate check (`duplicates.py`) makes sure these photos
    do not already belong to another student; `confirm_*` and `distinct_reason` are the
    director's answers to its questions, sent with a second attempt.
    """
    if not settings.enroll_min_photos <= len(photos) <= settings.enroll_max_photos:
        raise EnrollmentError(
            "wrong_photo_count",
            f"Enrollment needs between {settings.enroll_min_photos} and "
            f"{settings.enroll_max_photos} photos; {len(photos)} were sent",
        )

    try:
        results = await pool.embed_photos(photos)
    except InferenceUnavailableError as exc:
        raise APIError(503, "model_unavailable", str(exc)) from exc

    problems = _check_photos(results)
    if problems:
        raise EnrollmentError(
            "photos_rejected", "Some photos could not be used for enrollment", problems
        )

    vectors = [photo.faces[0].embedding for photo in results]
    if any(len(vector) != EMBEDDING_DIMENSIONS for vector in vectors):
        raise APIError(500, "bad_embedding", "The model returned an unexpected embedding size")

    consistency = _weakest_pair(vectors)
    if consistency < settings.enroll_consistency:
        # The usual cause is a batch that mixes people. Refuse the whole batch: a partial
        # enrollment would attach somebody else's face to this student permanently.
        raise EnrollmentError(
            "inconsistent_photos",
            "These photos do not appear to show the same person "
            f"(agreement {consistency:.2f}, minimum {settings.enroll_consistency:.2f}). "
            "Re-take them, one person per photo.",
        )

    info = pool.model_info
    if info is None:  # pragma: no cover - embed_photos would have raised
        raise APIError(503, "model_unavailable", "The face recognition model is not loaded")

    # One face, one identity: from here to the commit, one enrollment per university at a time,
    # so the check below and the save cannot interleave with another director's.
    hashes = [duplicates.photo_sha256(payload) for payload in photos]
    await duplicates.lock_enrollments(session, student.university_id)
    matches = await duplicates.find_duplicates(
        session,
        university_id=student.university_id,
        student_id=student.id,
        model_version=info.model_version,
        vectors=vectors,
        hashes=hashes,
        thresholds=duplicates.thresholds_from(settings),
    )
    resolution = await duplicates.resolve(
        session,
        principal=principal,
        student=student,
        matches=matches,
        confirm_possible_match=confirm_possible_match,
        confirm_distinct_from=confirm_distinct_from,
        distinct_reason=distinct_reason,
    )

    # Only now, once the whole batch has been accepted: a refused re-enrollment must leave the
    # student's existing enrollment intact rather than destroying it.
    await session.execute(delete(FaceEmbedding).where(FaceEmbedding.student_id == student.id))
    await session.execute(delete(FacePhotoHash).where(FacePhotoHash.student_id == student.id))
    session.add_all(
        FaceEmbedding(
            student_id=student.id, embedding=list(vector), model_version=info.model_version
        )
        for vector in vectors
    )
    session.add_all(
        FacePhotoHash(university_id=student.university_id, student_id=student.id, sha256=sha256)
        for sha256 in dict.fromkeys(hashes)  # the same file twice in one batch is one row
    )
    session.add_all(resolution.pairs)
    session.add_all(resolution.audit)
    try:
        await session.flush()
    except IntegrityError as exc:
        # The last safety net behind the lock: the same file already stands for another student.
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

    return EnrollmentResult(
        student_id=student.id,
        photos_accepted=len(vectors),
        model_version=info.model_version,
        consistency=consistency,
    )


async def clear_enrollment(session: AsyncSession, student_id: uuid.UUID) -> int:
    """Remove a student's biometric data. Used to re-enroll, and to honour a deletion request.

    The photos' fingerprints go with it, so those files may stand for somebody else later.
    """
    result = cast(
        "CursorResult[Any]",
        await session.execute(delete(FaceEmbedding).where(FaceEmbedding.student_id == student_id)),
    )
    await session.execute(delete(FacePhotoHash).where(FacePhotoHash.student_id == student_id))
    return int(result.rowcount or 0)
