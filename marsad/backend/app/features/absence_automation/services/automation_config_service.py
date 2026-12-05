import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.absence_automation.dto import AutomationConfigUpdate
from app.features.absence_automation.models import AbsenceAutomationConfig
from app.features.absence_automation.repositories import (
    automation_config_repository,
    reference_repository,
)
from app.features.absence_automation.validators import course_in_university
from app.features.reference import Course
from app.shared.middleware.authenticate import Principal


async def course_in_scope(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    return course_in_university(
        await reference_repository.course(session, course_id), principal.university.id
    )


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
