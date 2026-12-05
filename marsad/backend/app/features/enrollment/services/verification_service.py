import uuid
from dataclasses import dataclass

from mrsad_ml import DECISION_CANDIDATES, Candidate, MatchDecision, decide
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.enrollment.repositories import embedding_repository, student_repository
from app.features.enrollment.services import agreement_service, recognition_service
from app.features.enrollment.validators import loaded_model, require_one_face
from app.features.inference import FaceInference, InferenceUnavailableError, thresholds_from
from app.shared.config import Settings
from app.shared.errors import APIError


@dataclass(frozen=True)
class Verification:
    decision: MatchDecision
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
    info = loaded_model(pool.model_info)
    require_one_face(len(faces))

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


async def candidate_names(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """The candidates' names, for the director checking the capture."""
    return await student_repository.names_for(session, ids)
