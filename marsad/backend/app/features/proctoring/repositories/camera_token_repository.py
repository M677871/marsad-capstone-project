"""Room-camera pairing codes (hashes only), and the exam a redeemed code belongs to."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.proctoring.models import CameraToken, ExamSession


async def live(session: AsyncSession, *, now: datetime) -> list[CameraToken]:
    """Every code not revoked and not expired, in any exam (a code cannot be looked up by value)."""
    return list(
        await session.scalars(
            select(CameraToken).where(
                CameraToken.revoked_at.is_(None), CameraToken.expires_at > now
            )
        )
    )


async def live_for_exam(
    session: AsyncSession, exam: ExamSession, *, now: datetime
) -> list[CameraToken]:
    return list(
        await session.scalars(
            select(CameraToken)
            .where(
                CameraToken.exam_session_id == exam.id,
                CameraToken.revoked_at.is_(None),
                CameraToken.expires_at > now,
            )
            .order_by(CameraToken.created_at)
        )
    )


async def exam_of(session: AsyncSession, token: CameraToken) -> ExamSession | None:
    return await session.get(ExamSession, token.exam_session_id)


def add(session: AsyncSession, token: CameraToken) -> None:
    session.add(token)


async def flush(session: AsyncSession) -> None:
    await session.flush()


async def labels(
    session: AsyncSession, exam: ExamSession, token_ids: list[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """The label of each of these paired cameras of this exam."""
    return {
        token_id: label
        for token_id, label in (
            await session.execute(
                select(CameraToken.id, CameraToken.label).where(
                    CameraToken.id.in_(token_ids), CameraToken.exam_session_id == exam.id
                )
            )
        ).tuples()
    }
