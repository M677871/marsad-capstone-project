"""A course's thresholds row (absent until a director sets them)."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.absence_automation.models import AbsenceAutomationConfig


async def for_course(session: AsyncSession, course_id: uuid.UUID) -> AbsenceAutomationConfig | None:
    config: AbsenceAutomationConfig | None = await session.scalar(
        select(AbsenceAutomationConfig).where(AbsenceAutomationConfig.course_id == course_id)
    )
    return config


def add(session: AsyncSession, config: AbsenceAutomationConfig) -> None:
    session.add(config)


async def refresh(session: AsyncSession, config: AbsenceAutomationConfig) -> None:
    await session.refresh(config)
