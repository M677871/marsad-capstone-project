"""Reading and setting a course's absence automation thresholds (spec §4.6)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import Course
from app.features.absence_automation.dto import AutomationConfigUpdate
from app.features.absence_automation.models import AbsenceAutomationConfig
from app.features.absence_automation.repositories import (
    automation_config_repository,
    reference_repository,
)


async def course_in_scope(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    course = await reference_repository.course(session, course_id)
    if course is None or course.university_id != principal.university.id:
        raise APIError(404, "course_not_found", "No such course in your university")
    return course


async def config_for(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> tuple[Course, AbsenceAutomationConfig | None]:
    """The course and its thresholds row, or None when nobody has set them."""
    course = await course_in_scope(session, principal, course_id)
    return course, await automation_config_repository.for_course(session, course_id)


async def set_thresholds(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, body: AutomationConfigUpdate
) -> tuple[Course, AbsenceAutomationConfig]:
    course = await course_in_scope(session, principal, course_id)
    config = await automation_config_repository.for_course(session, course_id)
    if config is None:
        config = AbsenceAutomationConfig(course_id=course_id, warning_threshold=1, drop_threshold=1)
        automation_config_repository.add(session, config)
    config.warning_threshold = body.warning_threshold
    config.drop_threshold = body.drop_threshold
    config.re_ask_interval = body.re_ask_interval
    config.updated_by = principal.sis_user_id
    await session.commit()
    await automation_config_repository.refresh(session, config)
    return course, config
