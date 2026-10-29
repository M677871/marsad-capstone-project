"""Absence automation config and drop prompts (spec §4.6).

Note what is **not** here: nothing sends a warning letter on request. Notices are a consequence
of an absence becoming final, never something a person triggers, which is why the only writes in
this module are the per-course thresholds and the answer to a drop prompt.
"""

import uuid

from fastapi import APIRouter, BackgroundTasks, Request

from app.core.dependencies import (
    DBSession,
    DirectorUser,
    Now,
    TeachingUser,
    UniversityUser,
    get_channels,
    get_event_hub,
    get_sessionmaker,
    get_sis_client,
)
from app.core.dto import SessionCourse
from app.core.notifications import outbox as notifications
from app.core.realtime.hub import Event
from app.core.reference.models.academic import Course
from app.features.absence_automation.dto import (
    AutomationConfigResponse,
    AutomationConfigUpdate,
    DropDecisionRequest,
    DropDecisionResponse,
    DropPromptResponse,
)
from app.features.absence_automation.models import DropDecisionPrompt
from app.features.absence_automation.repositories import (
    drop_prompt_repository,
    reference_repository,
)
from app.features.absence_automation.services import automation_config_service, drop_prompt_service
from app.features.absence_automation.services import drop_decision_service as drop_decisions
from app.features.absence_automation.services import state_machine as absence_automation

router = APIRouter(tags=["automation"])


def _summary(course: Course) -> SessionCourse:
    return SessionCourse(
        id=course.id, course_code=course.course_code, course_name=course.course_name
    )


# -- per-course configuration -------------------------------------------------------------------


@router.get("/courses/{course_id}/automation-config", response_model=AutomationConfigResponse)
async def get_config(
    course_id: uuid.UUID, principal: UniversityUser, session: DBSession
) -> AutomationConfigResponse:
    course, config = await automation_config_service.config_for(session, principal, course_id)
    if config is None:
        return AutomationConfigResponse(
            course=_summary(course),
            warning_threshold=absence_automation.DEFAULT_WARNING_THRESHOLD,
            drop_threshold=absence_automation.DEFAULT_DROP_THRESHOLD,
            re_ask_interval=absence_automation.DEFAULT_RE_ASK_INTERVAL,
            is_default=True,
            updated_by=None,
            updated_at=None,
        )
    return AutomationConfigResponse(
        course=_summary(course),
        warning_threshold=config.warning_threshold,
        drop_threshold=config.drop_threshold,
        re_ask_interval=config.re_ask_interval,
        is_default=False,
        updated_by=config.updated_by,
        updated_at=config.updated_at,
    )


@router.put("/courses/{course_id}/automation-config", response_model=AutomationConfigResponse)
async def set_config(
    course_id: uuid.UUID,
    body: AutomationConfigUpdate,
    principal: DirectorUser,
    session: DBSession,
) -> AutomationConfigResponse:
    """Set the thresholds for one course. Director only — it decides who gets dropped."""
    course, config = await automation_config_service.set_thresholds(
        session, principal, course_id, body
    )
    return AutomationConfigResponse(
        course=_summary(course),
        warning_threshold=config.warning_threshold,
        drop_threshold=config.drop_threshold,
        re_ask_interval=config.re_ask_interval,
        is_default=False,
        updated_by=config.updated_by,
        updated_at=config.updated_at,
    )


# -- drop decision prompts -----------------------------------------------------------------------


async def _describe_prompt(session: DBSession, prompt: DropDecisionPrompt) -> DropPromptResponse:
    student, course, section = await reference_repository.prompt_subjects(session, prompt)
    return DropPromptResponse(
        id=prompt.id,
        student_id=prompt.student_id,
        student_name=student.name if student else "unknown",
        student_number=student.student_number if student else "",
        course=(
            _summary(course)
            if course
            else SessionCourse(id=prompt.course_id, course_code="", course_name="")
        ),
        section_id=prompt.section_id,
        section_name=section.section_name if section else "",
        absence_count=prompt.absence_count,
        status=prompt.status,
        message=absence_automation.prompt_message(
            student.name if student else "This student",
            prompt.absence_count,
            course.course_name if course else "this course",
        ),
        last_error=prompt.last_error,
        created_at=prompt.created_at,
    )


@router.get("/drop-prompts", response_model=list[DropPromptResponse])
async def list_prompts(principal: TeachingUser, session: DBSession) -> list[DropPromptResponse]:
    """Prompts still waiting on a decision, including ones whose SIS drop failed."""
    prompts = await drop_prompt_repository.open_for(session, principal)
    return [await _describe_prompt(session, prompt) for prompt in prompts]


@router.post("/drop-prompts/{prompt_id}/decision", response_model=DropDecisionResponse)
async def decide(
    prompt_id: uuid.UUID,
    body: DropDecisionRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    background: BackgroundTasks,
    now: Now,
) -> DropDecisionResponse:
    """Answer a drop prompt.

    **Yes** drops in the SIS first and only then in Mrsad; if the SIS refuses, nothing local
    changes and this returns 502 so the instructor can retry.
    """
    prompt = await drop_prompt_service.require_open_prompt(session, principal, prompt_id)
    sis_client = get_sis_client(request)

    if body.decision == "yes":
        result = await drop_decisions.decide_yes(
            session, sis_client, prompt, principal, reason=body.reason, now=now
        )
    else:
        result = await drop_decisions.decide_no(
            session, prompt, principal, reason=body.reason, now=now
        )

    # Sent after the commit: a mail server being down must not undo the decision.
    await notifications.commit_and_deliver(
        session,
        result.queued,
        sessionmaker=get_sessionmaker(request),
        channels=get_channels(request),
        background=background,
    )

    get_event_hub(request).publish(
        Event(
            type="drop_prompt.decided",
            payload={
                "prompt_id": str(prompt.id),
                "status": prompt.status.value,
                "dropped": result.dropped,
            },
            section_ids=frozenset({prompt.section_id}),
            university_id=principal.university.id,
        )
    )
    return DropDecisionResponse(
        prompt=await _describe_prompt(session, prompt),
        dropped=result.dropped,
        notifications_queued=len(result.queued),
    )
