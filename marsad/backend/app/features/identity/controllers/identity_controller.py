import uuid
from typing import Annotated

from fastapi import Depends, Query

from app.features.identity.dependencies import get_branding_service
from app.features.identity.dto import BrandingResponse, MeResponse, SectionResponse
from app.features.identity.services import (
    BrandingService,
    branding_service,
    profile_service,
    section_service,
)
from app.features.reference import UniversitySummary
from app.features.sis import SIS
from app.shared.dependencies import DBSession
from app.shared.middleware.authenticate import UniversityUser


async def get_me(principal: UniversityUser, sis_client: SIS) -> MeResponse:
    profile = await profile_service.profile_of(principal, sis_client)
    return MeResponse(
        role=principal.role,
        sis_user_id=principal.claims.user_id,
        token_expires_at=principal.claims.expires_at,
        university=UniversitySummary.model_validate(principal.university),
        profile=profile,
    )


async def get_branding(
    principal: UniversityUser,
    branding: Annotated[BrandingService, Depends(get_branding_service)],
) -> BrandingResponse:
    university = await branding_service.branding_for(
        branding, principal.university.sis_university_id
    )
    return BrandingResponse(
        university_id=principal.university.id, name=university.name, logo_url=university.logo_url
    )


async def list_sections(
    principal: UniversityUser,
    session: DBSession,
    semester_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[SectionResponse]:
    """Sections visible to the caller: all (director), assigned (instructor), enrolled (student)."""
    sections = await section_service.visible_sections(session, principal, semester_id=semester_id)
    return [SectionResponse.model_validate(section) for section in sections]
