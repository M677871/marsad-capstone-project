"""Who am I, my university's branding, and the sections I can see."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import selectinload

from app.core.deps import SIS, DBSession, UniversityUser
from app.core.enums import Role
from app.core.errors import APIError
from app.core.identity.access import visible_sections
from app.core.reference.academic import CourseSection
from app.core.schemas import UniversitySummary
from app.core.sis_client import SISError, SISUnavailableError
from app.features.identity.branding import BrandingService
from app.features.identity.deps import get_branding_service
from app.features.identity.schemas import (
    BrandingResponse,
    DirectorProfile,
    InstructorProfile,
    MeResponse,
    Profile,
    SectionResponse,
    StudentProfile,
)

router = APIRouter(tags=["identity"])


@router.get("/me", response_model=MeResponse)
async def get_me(principal: UniversityUser, sis_client: SIS) -> MeResponse:
    profile: Profile
    if principal.student is not None:
        profile = StudentProfile.model_validate(principal.student)
    elif principal.instructor is not None:
        profile = InstructorProfile.model_validate(principal.instructor)
    else:
        # Directors have no synced row; their display name comes from the SIS userinfo endpoint.
        try:
            info = await sis_client.get_userinfo(principal.token)
        except SISUnavailableError as exc:
            raise APIError(503, "sis_unavailable", "The SIS is unreachable") from exc
        except SISError as exc:
            raise APIError(502, "sis_error", "Could not load your profile from the SIS") from exc
        if info.user.id != principal.claims.user_id or info.user.role != Role.DIRECTOR.value:
            raise APIError(502, "sis_contract_error", "SIS userinfo does not match the session")
        profile = DirectorProfile(name=info.profile.name if info.profile else None)

    return MeResponse(
        role=principal.role,
        sis_user_id=principal.claims.user_id,
        token_expires_at=principal.claims.expires_at,
        university=UniversitySummary.model_validate(principal.university),
        profile=profile,
    )


@router.get("/branding", response_model=BrandingResponse)
async def get_branding(
    principal: UniversityUser,
    branding: Annotated[BrandingService, Depends(get_branding_service)],
) -> BrandingResponse:
    try:
        university = await branding.get(principal.university.sis_university_id)
    except SISUnavailableError as exc:
        raise APIError(503, "sis_unavailable", "The SIS is unreachable") from exc
    except SISError as exc:
        raise APIError(502, "sis_error", "Could not load university branding from the SIS") from exc
    return BrandingResponse(
        university_id=principal.university.id, name=university.name, logo_url=university.logo_url
    )


@router.get("/sections", response_model=list[SectionResponse])
async def list_sections(
    principal: UniversityUser,
    session: DBSession,
    semester_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[SectionResponse]:
    """Sections visible to the caller: all (director), assigned (instructor), enrolled (student)."""
    statement = visible_sections(principal).options(
        selectinload(CourseSection.course),
        selectinload(CourseSection.semester),
        selectinload(CourseSection.instructor),
    )
    if semester_id is not None:
        statement = statement.where(CourseSection.semester_id == semester_id)
    sections = await session.scalars(statement)
    ordered = sorted(sections, key=lambda s: (s.course.course_code, s.section_name))
    return [SectionResponse.model_validate(section) for section in ordered]
