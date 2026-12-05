import uuid

from fastapi import Query, Request

from app.features.enrollment.dto import (
    EnrolledStudentsResponse,
    EnrollmentStatusResponse,
    StudentSummary,
)
from app.features.enrollment.dto.student_list_dto import MAX_PAGE, MAX_QUERY_LENGTH, EnrollmentState
from app.features.enrollment.services import student_search_service
from app.features.inference import get_inference_pool
from app.shared.dependencies import DBSession
from app.shared.middleware.authorize import DirectorUser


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
    """Every student in the director's university, with their enrollment state."""
    pool = get_inference_pool(request)
    current = pool.model_info.model_version if pool.model_info else None

    found, total = await student_search_service.find_students(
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
        await student_search_service.stale_enrollments(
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
