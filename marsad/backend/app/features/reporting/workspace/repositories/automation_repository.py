"""Absence automation's rows (spec §4.6), as the workspace reads them."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DropPromptStatus
from app.features.absence_automation import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    DropDecisionPrompt,
)

if TYPE_CHECKING:
    from app.features.reporting.workspace.services.report_filters import ReportScope


async def configured_thresholds(session: AsyncSession, course_id: uuid.UUID) -> uuid.UUID | None:
    """The id of the course's own threshold row, or None when it runs on the defaults."""
    configured: uuid.UUID | None = await session.scalar(
        select(AbsenceAutomationConfig.id).where(AbsenceAutomationConfig.course_id == course_id)
    )
    return configured


async def automation_states(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, AbsenceAutomationState]:
    rows = await session.scalars(
        select(AbsenceAutomationState).where(
            AbsenceAutomationState.student_id.in_(student_ids),
            AbsenceAutomationState.course_id == scope.course.id,
            AbsenceAutomationState.semester_id == scope.semester.id,
        )
    )
    return {state.student_id: state for state in rows}


async def drop_prompts(
    session: AsyncSession, scope: ReportScope, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[DropDecisionPrompt]]:
    """Every drop prompt per student, oldest first."""
    rows = await session.scalars(
        select(DropDecisionPrompt)
        .where(
            DropDecisionPrompt.student_id.in_(student_ids),
            DropDecisionPrompt.course_id == scope.course.id,
            DropDecisionPrompt.semester_id == scope.semester.id,
        )
        .order_by(DropDecisionPrompt.created_at)
    )
    grouped: dict[uuid.UUID, list[DropDecisionPrompt]] = defaultdict(list)
    for prompt in rows:
        grouped[prompt.student_id].append(prompt)
    return grouped


async def prompt_tallies(session: AsyncSession, scope: ReportScope) -> dict[DropPromptStatus, int]:
    if not scope.sections:
        return {}
    rows = await session.execute(
        select(DropDecisionPrompt.status, func.count(DropDecisionPrompt.id))
        .where(
            DropDecisionPrompt.course_id == scope.course.id,
            DropDecisionPrompt.semester_id == scope.semester.id,
            DropDecisionPrompt.section_id.in_(scope.section_ids),
        )
        .group_by(DropDecisionPrompt.status)
    )
    return {status: int(count) for status, count in rows.tuples()}
