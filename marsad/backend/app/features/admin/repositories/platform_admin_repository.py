from sqlalchemy import func, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.models.platform_admin import PlatformAdmin
from app.core.reference.models.people import Instructor, Student


async def by_email(session: AsyncSession, email: str) -> PlatformAdmin | None:
    admin: PlatformAdmin | None = await session.scalar(
        select(PlatformAdmin).where(PlatformAdmin.email == email)
    )
    return admin


async def all_in_creation_order(session: AsyncSession) -> list[PlatformAdmin]:
    rows = await session.scalars(
        select(PlatformAdmin).order_by(PlatformAdmin.created_at, PlatformAdmin.email)
    )
    return list(rows)


async def email_belongs_to_university_user(session: AsyncSession, email: str) -> bool:
    """Whether a synced student or instructor signs in with this email. The one sign-in page
    tries Platform Admin accounts first, so such an account would lock that person out.
    Directors have no local row, so they cannot be checked here."""
    people = union_all(
        select(Student.id).where(func.lower(Student.email) == email),
        select(Instructor.id).where(func.lower(Instructor.email) == email),
    ).subquery()
    found = await session.scalar(select(func.count()).select_from(people))
    return bool(found)
