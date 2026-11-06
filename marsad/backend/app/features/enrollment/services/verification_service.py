"""Checking a fresh capture against the enrolled students: the honest "did enrollment work".

The capture is matched against the whole university, not just the expected student, so a capture
that looks more like somebody else is reported as such instead of being quietly confirmed.
"""

import uuid
from dataclasses import dataclass

from mrsad_ml import DECISION_CANDIDATES, Candidate, MatchDecision, decide
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import APIError
from app.core.inference import FaceInference, InferenceUnavailableError, thresholds_from
from app.features.enrollment.repositories import embedding_repository
from app.features.enrollment.services import agreement_service, recognition_service


@dataclass(frozen=True)
class Verification:
    decision: MatchDecision
    #: The two nearest students, nearest first.
    candidates: list[Candidate]
    faces_detected: int
    model_version: str


async def verify_capture(
    session: AsyncSession,
    pool: FaceInference,
    settings: Settings,
    *,
    university_id: uuid.UUID,
    payloads: list[bytes],
) -> Verification:
    try:
        results = await pool.embed_photos(payloads)
    except InferenceUnavailableError as exc:
        raise APIError(503, "model_unavailable", str(exc)) from exc

    faces = results[0].faces
    info = pool.model_info
    if info is None:  # pragma: no cover
        raise APIError(503, "model_unavailable", "The face recognition model is not loaded")
    if len(faces) != 1:
        raise APIError(
            422,
            "no_face_detected" if not faces else "multiple_faces",
            "The capture must contain exactly one face"
            + (f"; {len(faces)} were detected" if faces else ""),
        )

    candidates = await embedding_repository.best_per_student(
        session,
        university_id=university_id,
        model_version=info.model_version,
        embedding=faces[0].embedding,
        limit=DECISION_CANDIDATES,
        combine=settings.match_combine,
    )
    thresholds = thresholds_from(settings)
    decision, _twin = await recognition_service.guard_confirmed_twins(
        session,
        decide(candidates, thresholds),
        candidates,
        margin=settings.twin_review_margin,
    )
    decision = await agreement_service.guard_photo_agreement(
        session,
        decision,
        embedding=faces[0].embedding,
        model_version=info.model_version,
        thresholds=thresholds,
        enabled=settings.match_two_photo_agreement,
    )
    return Verification(
        decision=decision,
        candidates=candidates,
        faces_detected=len(faces),
        model_version=info.model_version,
    )
