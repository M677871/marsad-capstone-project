import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.enrollment.dto.student_list_dto import EnrollmentState
from app.features.enrollment.repositories import embedding_repository, student_search_repository
from app.features.enrollment.repositories.embedding_repository import StaleEnrollments
from app.features.enrollment.repositories.student_search_repository import StudentRow


async def find_students(
    session: AsyncSession,
    *,
    university_id: uuid.UUID,
    current_model_version: str | None,
    q: str | None,
    state: EnrollmentState | None,
    section_id: uuid.UUID | None,
    limit: int | None,
    offset: int,
) -> tuple[list[StudentRow], int]:
    """The matching students of this university, a page of them, and how many match in all."""
    return await student_search_repository.find_students(
        session,
        university_id=university_id,
        current_model_version=current_model_version,
        q=q,
        state=state,
        section_id=section_id,
        limit=limit,
        offset=offset,
    )


async def stale_enrollments(
    session: AsyncSession, *, model_version: str, university_id: uuid.UUID
) -> StaleEnrollments:
    """How many of this university's students carry embeddings from another checkpoint."""
    return await embedding_repository.stale_enrollments(
        session, model_version=model_version, university_id=university_id
    )
