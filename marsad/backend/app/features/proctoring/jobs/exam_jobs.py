from __future__ import annotations

import logging
import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.notifications import outbox as notifications
from app.core.notifications.channels import Channels
from app.core.realtime.hub import EventHub
from app.features.absence_automation import DropDecisionPrompt
from app.features.absence_automation import drop_decision_service as drop_decisions
from app.features.proctoring.models import ExamSession
from app.features.proctoring.repositories import exam_repository
from app.features.proctoring.services import exam_absence_service as exam_absences
from app.features.proctoring.services import exam_service
from app.features.proctoring.services import live_proctoring_service as live_proctoring
from app.features.proctoring.services.live_exam_registry import LiveExamRegistry

logger = logging.getLogger("app.ticker")


async def close_due_grace_windows(
    session: AsyncSession,
    *,
    hub: EventHub,
    channels: Channels,
    sessionmaker: async_sessionmaker[AsyncSession],
    now: datetime,
) -> list[ExamSession]:
    """Settle pre-attendance for every exam whose grace window has run out (spec 4.5 step 4)."""
    due = await exam_repository.grace_open_for_update(session)
    closed: list[ExamSession] = []
    queued: list[notifications.Queued] = []
    prompts: list[tuple[uuid.UUID, DropDecisionPrompt]] = []
    for exam in due:
        if exam_service.grace_closes_at(exam) > now:
            continue
        result = await exam_service.close_grace_window(session, exam, now=now)
        fallout = await exam_absences.handle_absences(session, exam, result.absent, now=now)
        queued += fallout.queued
        prompts += [
            (exam.university_id, outcome.prompt_created)
            for outcome in fallout.automation
            if outcome.prompt_created is not None
        ]
        closed.append(exam)
        logger.info(
            "exam %s grace window closed: %d present, %d absent, %d notices queued",
            exam.id,
            len(result.present),
            len(result.absent),
            len(fallout.queued),
        )
    if closed:
        await notifications.commit_and_deliver(
            session, queued, sessionmaker=sessionmaker, channels=channels
        )
    for university_id, prompt in prompts:
        drop_decisions.publish_prompt(hub, prompt, university_id=university_id)
    for exam in closed:
        counts = await exam_service.pre_attendance_counts(session, exam)
        live_proctoring.publish_exam_state(
            hub, exam, present=counts["present"], absent=counts["absent"], now=now
        )
    return closed


async def end_overdue_exams(
    session: AsyncSession,
    *,
    hub: EventHub,
    exams: LiveExamRegistry,
    now: datetime,
) -> list[ExamSession]:
    """Stop monitoring exams past their scheduled end."""
    due = await exam_repository.overdue_for_update(session, now=now)
    ended: list[ExamSession] = []
    for exam in due:
        await exam_service.end_exam(session, exam, now=now)
        ended.append(exam)
    if ended:
        await session.commit()

    for exam in ended:
        live = exams.close(exam.id)
        if live is not None:
            live.watcher.close_all(now=now)
        counts = await exam_service.pre_attendance_counts(session, exam)
        live_proctoring.publish_exam_state(
            hub, exam, present=counts["present"], absent=counts["absent"], now=now
        )
        logger.info("exam %s ended automatically at its scheduled end", exam.id)
    return ended
