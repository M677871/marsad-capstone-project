"""The Platform Admin account behind an identifier, if any (the login's local branch)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity.models.platform_admin import PlatformAdmin


async def by_email(session: AsyncSession, email: str) -> PlatformAdmin | None:
    admin: PlatformAdmin | None = await session.scalar(
        select(PlatformAdmin).where(PlatformAdmin.email == email)
    )
    return admin
