"""Resolves a verified SIS token to a Mrsad principal (IMPLEMENTATION_PLAN §6.3).

Role and university always come from the VERIFIED token. Local data only supplies the tenant
record and, for students/instructors, the synced profile row used for scoping.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import SISClaims
from app.core.enums import Role, StudentStatus
from app.core.errors import APIError
from app.core.reference.models.people import Instructor, Student
from app.core.reference.models.tenant import University
from app.core.reference.services.sync import SyncService


@dataclass(frozen=True)
class Principal:
    token: str  # the raw SIS token, forwarded to the SIS when a human must authorize (e.g. drop)
    claims: SISClaims
    university: University
    student: Student | None = None
    instructor: Instructor | None = None

    @property
    def role(self) -> Role:
        return self.claims.role

    @property
    def sis_user_id(self) -> str:
        """The SIS user id from the VERIFIED token — what audit columns record as the actor."""
        return self.claims.user_id


async def _find_profile(
    session: AsyncSession, claims: SISClaims, university_id: uuid.UUID
) -> Student | Instructor | None:
    if claims.role is Role.STUDENT:
        student: Student | None = await session.scalar(
            select(Student).where(
                Student.university_id == university_id, Student.sis_user_id == claims.user_id
            )
        )
        return student
    instructor: Instructor | None = await session.scalar(
        select(Instructor).where(
            Instructor.university_id == university_id, Instructor.sis_user_id == claims.user_id
        )
    )
    return instructor


async def resolve_principal(
    session: AsyncSession, sync_service: SyncService, token: str, claims: SISClaims
) -> Principal:
    university = await session.scalar(
        select(University).where(University.sis_university_id == claims.university_id)
    )
    if university is None or not university.is_active:
        raise APIError(403, "university_not_onboarded", "Your university is not onboarded to Mrsad")

    # Directors are authorized university-wide by their verified role; the SIS roster API does
    # not expose directors, so there is no local profile row for them.
    if claims.role is Role.DIRECTOR:
        return Principal(token=token, claims=claims, university=university)

    profile = await _find_profile(session, claims, university.id)
    if profile is None:
        # A user created in the SIS after the last sync: sync once, then look again.
        await sync_service.lazy_sync(university.id)
        profile = await _find_profile(session, claims, university.id)
    if profile is None:
        raise APIError(
            403,
            "profile_not_found",
            "Your SIS account is not in Mrsad's synced data yet. Ask your director to sync the "
            "university, then try again.",
        )

    if isinstance(profile, Student):
        if profile.status is not StudentStatus.ACTIVE:
            raise APIError(403, "account_inactive", "This student account is inactive")
        return Principal(token=token, claims=claims, university=university, student=profile)
    return Principal(token=token, claims=claims, university=university, instructor=profile)
