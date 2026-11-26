from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog
from app.features.enrollment.models import FacePhotoHash

ENROLLMENT_LOCK_NAMESPACE = 0x4D525344


async def lock_enrollments(session: AsyncSession, university_id: uuid.UUID) -> None:
    """Serialise the duplicate check and the save per university."""
    key = int.from_bytes(university_id.bytes[:4], "big", signed=True)
    await session.execute(select(func.pg_advisory_xact_lock(ENROLLMENT_LOCK_NAMESPACE, key)))


async def other_students_with_hashes(
    session: AsyncSession, *, university_id: uuid.UUID, student_id: uuid.UUID, hashes: Sequence[str]
) -> Sequence[Row[tuple[uuid.UUID, str]]]:
    """Other students of the university who already have one of these files."""
    rows = await session.execute(
        select(FacePhotoHash.student_id, FacePhotoHash.sha256).where(
            FacePhotoHash.university_id == university_id,
            FacePhotoHash.sha256.in_(set(hashes)),
            FacePhotoHash.student_id != student_id,
        )
    )
    return rows.all()


def add_audit(session: AsyncSession, row: ManualOverrideLog) -> None:
    session.add(row)
