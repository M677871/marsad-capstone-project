"""Biometric enrollment endpoints (spec §4.3, plan §7.2) — Director only.

Enrollment is a deliberate administrative act: it attaches a person's face to a student record,
so it is restricted to directors and every refusal says exactly which photo failed and why.

The uploaded photos never leave memory. They are read from the multipart request, passed to the
inference pool, and dropped. No path here writes an image to disk, to the database, or to a log.
"""

import uuid

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from mrsad_ml import Thresholds, decide
from sqlalchemy import select

from app.core.deps import AppSettings, DBSession, DirectorUser
from app.core.errors import APIError
from app.core.inference import InferencePool, InferenceUnavailableError
from app.core.reference.people import Student
from app.features.enrollment import recognition as recognition_service
from app.features.enrollment.schemas import (
    EnrolledStudentsResponse,
    EnrollmentResponse,
    EnrollmentStatusResponse,
    StudentSummary,
    VerificationMatch,
    VerificationResponse,
)
from app.features.enrollment.search import (
    MAX_PAGE,
    MAX_QUERY_LENGTH,
    EnrollmentState,
    find_students,
)
from app.features.enrollment.service import (
    PhotoProblem,
    clear_enrollment,
    enroll_student,
    require_enrollable_student,
)

router = APIRouter(tags=["enrollment"])

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _pool(request: Request) -> InferencePool:
    pool: InferencePool = request.app.state.inference_pool
    return pool


async def _read_photos(uploads: list[UploadFile], max_bytes: int) -> list[bytes]:
    """Read the uploads into memory, rejecting anything that is not a plausible photo.

    The size cap is enforced on the bytes actually read, not on a client-supplied header.
    """
    problems: list[PhotoProblem] = []
    photos: list[bytes] = []
    for index, upload in enumerate(uploads):
        if upload.content_type not in ALLOWED_IMAGE_TYPES:
            problems.append(
                PhotoProblem(
                    index,
                    "unsupported_type",
                    f"{upload.content_type or 'unknown type'} is not a supported image format",
                )
            )
            continue
        payload = await upload.read()
        await upload.close()
        if len(payload) > max_bytes:
            problems.append(
                PhotoProblem(
                    index,
                    "photo_too_large",
                    f"Larger than {max_bytes // 1024 // 1024} MB",
                )
            )
            continue
        if not payload:
            problems.append(PhotoProblem(index, "empty_photo", "The file was empty"))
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


@router.get("/students", response_model=EnrolledStudentsResponse)
async def list_students(
    principal: DirectorUser,
    session: DBSession,
    request: Request,
    q: str | None = Query(
        None,
        max_length=MAX_QUERY_LENGTH,
        description="Search words, all of which must match: name, student number, SIS id, "
        "email, phone, or a course code or section name the student is enrolled in",
    ),
    enrollment: EnrollmentState | None = Query(
        None,
        description="enrolled, not_enrolled, or needs_review (enrolled with an older model)",
    ),
    section_id: uuid.UUID | None = Query(None, description="Only students in this section"),
    limit: int | None = Query(None, ge=1, le=MAX_PAGE, description="Page size (default: all)"),
    offset: int = Query(0, ge=0),
) -> EnrolledStudentsResponse:
    """Every student in the director's university, with their enrollment state.

    With no parameters this is the whole list, by name. `q`, the filters and `limit`/`offset`
    narrow it and page it; `total` counts every match.
    """
    pool = _pool(request)
    current = pool.model_info.model_version if pool.model_info else None

    found, total = await find_students(
        session,
        university_id=principal.university.id,
        current_model_version=current,
        q=q,
        state=enrollment,
        section_id=section_id,
        limit=limit,
        offset=offset,
    )
    rows = [
        EnrollmentStatusResponse(
            student=StudentSummary.model_validate(row.student),
            photo_count=row.photo_count,
            model_version=row.model_version,
            matches_current_model=bool(
                row.photo_count and current is not None and row.model_version == current
            ),
        )
        for row in found
    ]
    stale = (
        await recognition_service.stale_enrollments(
            session, model_version=current, university_id=principal.university.id
        )
        if current
        else None
    )
    return EnrolledStudentsResponse(
        students=rows,
        current_model_version=current,
        stale_students=stale.students if stale else 0,
        total=total,
    )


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
        _pool(request),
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

    pool = _pool(request)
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

    candidates = await recognition_service.best_per_student(
        session,
        university_id=principal.university.id,
        model_version=info.model_version,
        embedding=faces[0].embedding,
        limit=2,
        combine=settings.match_combine,
    )
    decision, _twin = await recognition_service.guard_confirmed_twins(
        session,
        decide(
            candidates,
            Thresholds(
                accept=settings.match_accept,
                review=settings.match_review,
                margin=settings.match_margin,
            ),
        ),
        candidates,
        margin=settings.twin_review_margin,
    )

    names = await _names_for(session, [candidate.student_id for candidate in candidates])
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
        faces_detected=len(faces),
        model_version=info.model_version,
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


async def _names_for(session: DBSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    statement = select(Student.id, Student.name).where(Student.id.in_(ids))
    rows = (await session.execute(statement)).all()
    return {row[0]: row[1] for row in rows}
