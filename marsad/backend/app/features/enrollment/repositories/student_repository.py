"""The students enrollment reads (synced from the SIS; never written here)."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.reference.models.people import Student


async def get(session: AsyncSession, student_id: uuid.UUID) -> Student | None:
    return await session.get(Student, student_id)


async def by_ids(session: AsyncSession, ids: list[uuid.UUID]) -> Sequence[Student]:
    return (await session.scalars(select(Student).where(Student.id.in_(ids)))).all()


async def names_for(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    statement = select(Student.id, Student.name).where(Student.id.in_(ids))
    rows = (await session.execute(statement)).all()
    return {row[0]: row[1] for row in rows}
