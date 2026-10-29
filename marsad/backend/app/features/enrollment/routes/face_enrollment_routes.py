"""Biometric enrollment endpoints (spec §4.3, plan §7.2) — Director only.

Enrollment is a deliberate administrative act: it attaches a person's face to a student record,
so it is restricted to directors and every refusal says exactly which photo failed and why.

The uploaded photos never leave memory. They are read from the multipart request, passed to the
inference pool, and dropped. No path here writes an image to disk, to the database, or to a log.
"""

import uuid

from fastapi import APIRouter, File, Form, Request, UploadFile

from app.core.dependencies import AppSettings, DBSession, DirectorUser, get_inference_pool
from app.core.errors import APIError
from app.features.enrollment.dto import EnrollmentResponse, VerificationMatch, VerificationResponse
from app.features.enrollment.repositories import student_repository
from app.features.enrollment.services import verification_service
from app.features.enrollment.services.enrollment_service import (
    clear_enrollment,
    enroll_student,
    require_enrollable_student,
)
from app.features.enrollment.validators import PhotoProblem, unsupported_type, unusable_payload

router = APIRouter(tags=["enrollment"])


async def _read_photos(uploads: list[UploadFile], max_bytes: int) -> list[bytes]:
    """Read the uploads into memory, rejecting anything that is not a plausible photo.

    The size cap is enforced on the bytes actually read, not on a client-supplied header.
    """
    problems: list[PhotoProblem] = []
    photos: list[bytes] = []
    for index, upload in enumerate(uploads):
        problem = unsupported_type(index, upload.content_type)
        if problem is not None:
            problems.append(problem)
            continue
        payload = await upload.read()
        await upload.close()
        problem = unusable_payload(index, payload, max_bytes)
        if problem is not None:
            problems.append(problem)
            continue
        photos.append(payload)

    if problems:
        raise APIError(
            422,
            "photos_rejected",
            "Some photos could not be used for enrollment",
            details={
                "photos": [
                    {"index": p.index, "code": p.code, "message": p.message} for p in problems
                ]
            },
        )
    return photos


@router.post(
    "/students/{student_id}/face-enrollment",
    response_model=EnrollmentResponse,
    status_code=201,
)
async def create_face_enrollment(
    student_id: uuid.UUID,
    principal: DirectorUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
    photos: list[UploadFile] = File(..., description="3-5 photos of one student"),
    confirm_possible_match: bool = Form(
        False,
        description="The director confirms this is a different person from the students a "
        "possible_duplicate_face refusal named",
    ),
    confirm_distinct_from: list[uuid.UUID] = Form(
        [],
        description="Students a duplicate_face refusal named (likely the same person) whom the "
        "director confirms are different people, e.g. identical twins",
    ),
    distinct_reason: str | None = Form(
        None, description="Required with confirm_distinct_from: why they are different people"
    ),
) -> EnrollmentResponse:
    """Enroll (or re-enroll) a student from photos held only in memory.

    Refused with 409 `duplicate_face` when the photos already belong to another student, and
    `possible_duplicate_face` when they are close enough to ask (ARCHITECTURE.md §5.9).
    """
    student = await require_enrollable_student(session, principal, student_id)
    payloads = await _read_photos(photos, settings.enroll_max_photo_bytes)

    result = await enroll_student(
        session,
        get_inference_pool(request),
        settings,
        student=student,
        photos=payloads,
        principal=principal,
        confirm_possible_match=confirm_possible_match,
        confirm_distinct_from=confirm_distinct_from,
        distinct_reason=distinct_reason,
    )
    await session.commit()
    return EnrollmentResponse(
        student_id=result.student_id,
        photos_accepted=result.photos_accepted,
        model_version=result.model_version,
        consistency=result.consistency,
    )


@router.post("/students/{student_id}/face-enrollment/verify", response_model=VerificationResponse)
async def verify_face_enrollment(
    student_id: uuid.UUID,
    principal: DirectorUser,
    session: DBSession,
    settings: AppSettings,
    request: Request,
    photo: UploadFile = File(..., description="One fresh capture of the enrolled student"),
) -> VerificationResponse:
    """Check a fresh capture against the enrolled students.

    This is the honest version of "did enrollment work": the capture is matched against the
    **whole university**, not just this student, so a capture that looks more like somebody else
    is reported as such instead of being quietly confirmed.
    """
    student = await require_enrollable_student(session, principal, student_id)
    payloads = await _read_photos([photo], settings.enroll_max_photo_bytes)

    verification = await verification_service.verify_capture(
        session,
        get_inference_pool(request),
        settings,
        university_id=principal.university.id,
        payloads=payloads,
    )
    decision, candidates = verification.decision, verification.candidates

    names = await student_repository.names_for(
        session, [candidate.student_id for candidate in candidates]
    )
    best = candidates[0] if candidates else None
    runner_up = candidates[1] if len(candidates) > 1 else None
    return VerificationResponse(
        outcome=decision.outcome,
        # Deliberately the matcher's decision, not the nearest row: with one student enrolled,
        # the nearest row is always that student even when nothing was actually recognised.
        is_expected_student=decision.student_id == student.id,
        best=(
            VerificationMatch(
                student_id=best.student_id,
                name=names.get(best.student_id, "unknown"),
                similarity=best.similarity,
            )
            if best
            else None
        ),
        runner_up=(
            VerificationMatch(
                student_id=runner_up.student_id,
                name=names.get(runner_up.student_id, "unknown"),
                similarity=runner_up.similarity,
            )
            if runner_up
            else None
        ),
        faces_detected=verification.faces_detected,
        model_version=verification.model_version,
    )


@router.delete("/students/{student_id}/face-enrollment", status_code=204)
async def delete_face_enrollment(
    student_id: uuid.UUID, principal: DirectorUser, session: DBSession
) -> None:
    """Remove a student's biometric data entirely."""
    student = await require_enrollable_student(session, principal, student_id)
    removed = await clear_enrollment(session, student.id)
    if removed == 0:
        raise APIError(404, "not_enrolled", "This student has no enrollment photos")
    await session.commit()
