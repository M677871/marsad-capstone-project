"""A student's stored embeddings and photo fingerprints: replaced together, removed together."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from typing import Any, cast

from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog
from app.core.reference.models.people import Student
from app.features.enrollment.models import ConfirmedDistinctPair, FaceEmbedding, FacePhotoHash


async def enrollment_status(session: AsyncSession, student_id: uuid.UUID) -> tuple[int, str | None]:
    """How many embeddings a student has, and under which model version."""
    row = (
        await session.execute(
            select(func.count(FaceEmbedding.id), func.max(FaceEmbedding.model_version)).where(
                FaceEmbedding.student_id == student_id
            )
        )
    ).one()
    return int(row[0]), row[1]


async def delete_for_student(session: AsyncSession, student_id: uuid.UUID) -> int:
    """Remove a student's embeddings, then their photos' fingerprints. Returns the embeddings
    removed."""
    result = cast(
        "CursorResult[Any]",
        await session.execute(delete(FaceEmbedding).where(FaceEmbedding.student_id == student_id)),
    )
    await session.execute(delete(FacePhotoHash).where(FacePhotoHash.student_id == student_id))
    return int(result.rowcount or 0)


def add_enrollment(
    session: AsyncSession,
    *,
    student: Student,
    vectors: Sequence[Sequence[float]],
    model_version: str,
    hashes: Iterable[str],
    pairs: Sequence[ConfirmedDistinctPair],
    audit: Sequence[ManualOverrideLog],
) -> None:
    """The new enrollment's rows, in the order they have always been added."""
    session.add_all(
        FaceEmbedding(student_id=student.id, embedding=list(vector), model_version=model_version)
        for vector in vectors
    )
    session.add_all(
        FacePhotoHash(university_id=student.university_id, student_id=student.id, sha256=sha256)
        for sha256 in dict.fromkeys(hashes)  # the same file twice in one batch is one row
    )
    session.add_all(pairs)
    session.add_all(audit)


async def flush(session: AsyncSession) -> None:
    await session.flush()
