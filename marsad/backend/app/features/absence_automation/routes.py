"""Absence automation config and drop prompts (spec §4.6).

Note what is **not** here: nothing sends a warning letter on request. Notices are a consequence
of an absence becoming final, never something a person triggers, which is why the only writes in
this module are the per-course thresholds and the answer to a drop prompt.
"""

import uuid

from fastapi import APIRouter, BackgroundTasks, Request
from sqlalchemy import select

from app.core.deps import DBSession, DirectorUser, Now, TeachingUser, UniversityUser
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.notifications import outbox as notifications
from app.core.notifications.channels import Channels
from app.core.realtime.hub import Event, EventHub
from app.core.reference.academic import Course, CourseSection
from app.core.reference.people import Student
from app.core.schemas import SessionCourse
from app.features.absence_automation import decisions as drop_decisions
from app.features.absence_automation import state_machine as absence_automation
from app.features.absence_automation.models import (
    AbsenceAutomationConfig,
    DropDecisionPrompt,
)
from app.features.absence_automation.schemas import (
    AutomationConfigResponse,
    AutomationConfigUpdate,
    DropDecisionRequest,
    DropDecisionResponse,
    DropPromptResponse,
)

router = APIRouter(tags=["automation"])


def _channels(request: Request) -> Channels:
    channels: Channels = request.app.state.channels
    return channels


def _hub(request: Request) -> EventHub:
    hub: EventHub = request.app.state.event_hub
    return hub


async def _course_in_scope(
    session: DBSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    course = await session.get(Course, course_id)
    if course is None or course.university_id != principal.university.id:
        raise APIError(404, "course_not_found", "No such course in your university")
    return course


def _summary(course: Course) -> SessionCourse:
    return SessionCourse(
        id=course.id, course_code=course.course_code, course_name=course.course_name
    )


# -- per-course configuration -------------------------------------------------------------------


@router.get("/courses/{course_id}/automation-config", response_model=AutomationConfigResponse)
async def get_config(
    course_id: uuid.UUID, principal: UniversityUser, session: DBSession
) -> AutomationConfigResponse:
    course = await _course_in_scope(session, principal, course_id)
    config = await session.scalar(
        select(AbsenceAutomationConfig).where(AbsenceAutomationConfig.course_id == course_id)
    )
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
    course = await _course_in_scope(session, principal, course_id)
    config = await session.scalar(
        select(AbsenceAutomationConfig).where(AbsenceAutomationConfig.course_id == course_id)
    )
    if config is None:
        config = AbsenceAutomationConfig(course_id=course_id, warning_threshold=1, drop_threshold=1)
        session.add(config)
    config.warning_threshold = body.warning_threshold
    config.drop_threshold = body.drop_threshold
    config.re_ask_interval = body.re_ask_interval
    config.updated_by = principal.sis_user_id
    await session.commit()
    await session.refresh(config)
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
    student = await session.get(Student, prompt.student_id)
    course = await session.get(Course, prompt.course_id)
    section = await session.get(CourseSection, prompt.section_id)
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
    prompts = await drop_decisions.open_prompts_for(session, principal)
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
    prompt = await drop_decisions.prompt_for(session, principal, prompt_id)
    sis_client = request.app.state.sis_client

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
        sessionmaker=request.app.state.db.sessionmaker,
        channels=_channels(request),
        background=background,
    )

    _hub(request).publish(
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
