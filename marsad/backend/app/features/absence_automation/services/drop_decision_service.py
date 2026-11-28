from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit.models import ManualOverrideLog
from app.core.enums import DropPromptStatus, NotificationType, RecipientType
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.core.notifications import outbox as notifications
from app.core.notifications.templates import drop_reminder_student
from app.core.realtime.hub import Event, EventHub
from app.core.reference.models.academic import Course, CourseSection
from app.core.reference.models.people import Student
from app.core.sis_client import SISError, SISRosterWriter
from app.features.absence_automation.models import (
    AbsenceAutomationState,
    DropDecisionPrompt,
)
from app.features.absence_automation.services import state_machine as absence_automation

logger = logging.getLogger("app.automation")


@dataclass
class DecisionResult:
    prompt: DropDecisionPrompt
    dropped: bool
    queued: list[notifications.Queued]


async def _prompt_context(
    session: AsyncSession, prompt: DropDecisionPrompt
) -> tuple[Student, Course, CourseSection]:
    student = await session.get(Student, prompt.student_id)
    course = await session.get(Course, prompt.course_id)
    section = await session.get(CourseSection, prompt.section_id)
    if student is None or course is None or section is None:  # pragma: no cover
        raise APIError(404, "prompt_context_missing", "The prompt refers to data that is gone")
    return student, course, section


async def decide_yes(
    session: AsyncSession,
    sis_client: SISRosterWriter,
    prompt: DropDecisionPrompt,
    principal: Principal,
    *,
    reason: str | None,
    now: datetime,
) -> DecisionResult:
    """Drop the student: **SIS first**, then Marsad, both logged."""
    student, course, section = await _prompt_context(session, prompt)

    try:
        await sis_client.drop_enrollment(
            section.sis_section_id,
            student.sis_student_id,
            acting_user_token=principal.token,
        )
    except SISError as exc:
        prompt.status = DropPromptStatus.SIS_FAILED
        prompt.last_error = str(exc)
        await session.flush()
        await session.commit()
        logger.warning("drop rejected by the SIS for prompt %s: %s", prompt.id, exc)
        raise APIError(
            502,
            "sis_drop_failed",
            f"The SIS did not accept the drop, so nothing was changed in Marsad: {exc}. "
            "You can try again.",
            details={"prompt_id": str(prompt.id)},
        ) from exc

    await absence_automation.mark_dropped_locally(
        session,
        student_id=prompt.student_id,
        course_id=prompt.course_id,
        semester_id=prompt.semester_id,
        section_id=prompt.section_id,
        now=now,
    )
    prompt.status = DropPromptStatus.YES
    prompt.decided_by = principal.sis_user_id
    prompt.decided_at = now
    prompt.reason = reason
    prompt.last_error = None

    session.add(
        ManualOverrideLog(
            performed_by=principal.sis_user_id,
            performed_by_role=principal.role.value,
            action_type="drop_enrollment",
            target_record_id=str(prompt.id),
            reason=reason,
            details={
                "student_id": str(student.id),
                "sis_student_id": student.sis_student_id,
                "course_id": str(course.id),
                "section_id": str(section.id),
                "sis_section_id": section.sis_section_id,
                "absence_count": prompt.absence_count,
                "order": "sis_first_then_mrsad",
            },
        )
    )
    await session.flush()
    return DecisionResult(prompt=prompt, dropped=True, queued=[])


async def decide_no(
    session: AsyncSession,
    prompt: DropDecisionPrompt,
    principal: Principal,
    *,
    reason: str | None,
    now: datetime,
) -> DecisionResult:
    """Keep the student, remind them, and arrange to ask again (spec §4.6 No)."""
    student, course, section = await _prompt_context(session, prompt)

    prompt.status = DropPromptStatus.NO
    prompt.decided_by = principal.sis_user_id
    prompt.decided_at = now
    prompt.reason = reason

    state = await session.scalar(
        select(AbsenceAutomationState).where(
            AbsenceAutomationState.student_id == prompt.student_id,
            AbsenceAutomationState.course_id == prompt.course_id,
            AbsenceAutomationState.semester_id == prompt.semester_id,
        )
    )
    if state is not None:
        state.count_at_last_no = prompt.absence_count

    queued = await notifications.queue(
        session,
        type_=NotificationType.DROP_REMINDER,
        recipient=notifications.Recipient(
            type=RecipientType.STUDENT,
            id=student.id,
            name=student.name,
            email=student.email,
            phone=student.phone,
        ),
        message=drop_reminder_student(
            student_name=student.name,
            count=prompt.absence_count,
            course_name=course.course_name,
        ),
        scope=str(prompt.id),
        course_id=prompt.course_id,
        student_id=prompt.student_id,
    )

    session.add(
        ManualOverrideLog(
            performed_by=principal.sis_user_id,
            performed_by_role=principal.role.value,
            action_type="drop_declined",
            target_record_id=str(prompt.id),
            reason=reason,
            details={
                "student_id": str(student.id),
                "course_id": str(course.id),
                "section_id": str(section.id),
                "absence_count": prompt.absence_count,
            },
        )
    )
    await session.flush()
    return DecisionResult(prompt=prompt, dropped=False, queued=queued)


def publish_prompt(hub: EventHub, prompt: DropDecisionPrompt, *, university_id: uuid.UUID) -> None:
    """Spec §4.6: a drop prompt is a live alert **plus** a dashboard item, and never an email."""
    hub.publish(
        Event(
            type="drop_prompt.created",
            payload={
                "prompt_id": str(prompt.id),
                "student_id": str(prompt.student_id),
                "course_id": str(prompt.course_id),
                "absence_count": prompt.absence_count,
            },
            section_ids=frozenset({prompt.section_id}),
            university_id=university_id,
        )
    )
