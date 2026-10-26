"""Answering a drop-decision prompt (spec §4.6, the Yes/No paths).

This is the **only** place in Mrsad that writes to the SIS, and the order is not negotiable:

    1. the SIS accepts the drop        (the university's system of record)
    2. only then does Mrsad change anything locally
    3. both are logged

If step 1 fails, **nothing local changes**. A student "dropped in Mrsad but still enrolled in
the SIS" is the data-integrity problem the spec calls out by name, and the instructor is shown
the error and can retry — the SIS endpoint is idempotent, so retrying is safe.

The reverse ordering would be worse in a subtle way: the local write would almost always
succeed, so the failure would show up as a Mrsad record that quietly disagrees with the
registrar, which nobody would notice until a student was marked absent from a course they had
supposedly left.
"""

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
from app.core.identity.principal import Principal
from app.core.notifications import outbox as notifications
from app.core.notifications.templates import drop_reminder_student
from app.core.realtime.hub import Event, EventHub
from app.core.reference.academic import Course, CourseSection
from app.core.reference.people import Student
from app.core.sis_client import SISError
from app.core.sis_ports import SISRosterWriter
from app.features.absence_automation import state_machine as absence_automation
from app.features.absence_automation.models import (
    AbsenceAutomationState,
    DropDecisionPrompt,
)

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
    """Drop the student: **SIS first**, then Mrsad, both logged."""
    student, course, section = await _prompt_context(session, prompt)

    try:
        # Step 1. Mrsad's own service key AND the acting instructor's SIS token, so the SIS
        # independently authorizes the drop rather than trusting us.
        await sis_client.drop_enrollment(
            section.sis_section_id,
            student.sis_student_id,
            acting_user_token=principal.token,
        )
    except SISError as exc:
        # Step 1 failed: change NOTHING locally. Record why, so the instructor can retry.
        prompt.status = DropPromptStatus.SIS_FAILED
        prompt.last_error = str(exc)
        await session.flush()
        await session.commit()
        logger.warning("drop rejected by the SIS for prompt %s: %s", prompt.id, exc)
        raise APIError(
            502,
            "sis_drop_failed",
            f"The SIS did not accept the drop, so nothing was changed in Mrsad: {exc}. "
            "You can try again.",
            details={"prompt_id": str(prompt.id)},
        ) from exc

    # Step 2. The SIS said yes, so now Mrsad may agree with it.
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

    # Step 3.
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

    # `count_at_last_no` is what makes the next prompt fire `re_ask_interval` absences later.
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
        # Keyed to this prompt: a later "No" at a higher count is a different reminder and is
        # sent, but answering the same prompt twice is not.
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


async def open_prompts_for(session: AsyncSession, principal: Principal) -> list[DropDecisionPrompt]:
    """Prompts waiting on this instructor (or every one in a director's university)."""
    from app.core.identity.access import visible_sections

    visible = select(visible_sections(principal).subquery().c.id)
    statement = (
        select(DropDecisionPrompt)
        .where(
            DropDecisionPrompt.section_id.in_(visible),
            DropDecisionPrompt.status.in_([DropPromptStatus.PENDING, DropPromptStatus.SIS_FAILED]),
        )
        .order_by(DropDecisionPrompt.created_at)
    )
    return list((await session.scalars(statement)).all())


async def prompt_for(
    session: AsyncSession, principal: Principal, prompt_id: uuid.UUID
) -> DropDecisionPrompt:
    from app.core.identity.access import visible_sections

    visible = select(visible_sections(principal).subquery().c.id)
    prompt = await session.scalar(
        select(DropDecisionPrompt).where(
            DropDecisionPrompt.id == prompt_id, DropDecisionPrompt.section_id.in_(visible)
        )
    )
    if prompt is None:
        raise APIError(404, "prompt_not_found", "No such drop decision prompt")
    if prompt.status in (DropPromptStatus.YES, DropPromptStatus.NO):
        raise APIError(409, "already_decided", "That prompt has already been answered")
    return prompt


def publish_prompt(hub: EventHub, prompt: DropDecisionPrompt, *, university_id: uuid.UUID) -> None:
    """Spec §4.6: a drop prompt is a live alert **plus** a dashboard item, and never an email.

    Every path that can create one publishes through here — finalizing a session, and an exam
    whose grace window closed. An absence reached the drop threshold in an exam hall exactly as
    it could in a lecture, and the instructor should hear about it the same way.
    """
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
