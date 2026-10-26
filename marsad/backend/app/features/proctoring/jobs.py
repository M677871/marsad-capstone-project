"""The proctoring feature's scheduled transitions (spec §4.5, D-JOB-1).

* An exam whose grace window has run out settles its register: the absences, their notices
  (sent after the commit) and the §4.6 automation, through the same services as the button.
* An exam past its scheduled end stops monitoring, settling the register first if it never was.

`app/ticker.py` runs both on every tick. Moved here from `workers/ticker.py` in refactor
Step 4b, unchanged.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import ExamStatus
from app.core.notifications import outbox as notifications
from app.core.notifications.channels import Channels
from app.core.realtime.hub import EventHub
from app.features.absence_automation import decisions as drop_decisions
from app.features.absence_automation.models import DropDecisionPrompt
from app.features.proctoring import absences as exam_absences
from app.features.proctoring import live as live_proctoring
from app.features.proctoring import service as exam_service
from app.features.proctoring.live_state import LiveExamRegistry
from app.features.proctoring.models import ExamSession

logger = logging.getLogger("app.ticker")


async def close_due_grace_windows(
    session: AsyncSession,
    *,
    hub: EventHub,
    channels: Channels,
    sessionmaker: async_sessionmaker[AsyncSession],
    now: datetime,
) -> list[ExamSession]:
    """Settle pre-attendance for every exam whose grace window has run out (spec 4.5 step 4).

    This is where an exam absence is created, so it is also where the 4.5 notice and the 4.6
    automation start - both through the services Phase 7 already built.
    """
    due = list(
        await session.scalars(
            select(ExamSession)
            .where(ExamSession.status == ExamStatus.PRE_ATTENDANCE)
            .with_for_update(skip_locked=True)
        )
    )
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
    # Delivered after the commit, exactly as everywhere else: a mail server being down must not
    # undo an absence that has already been decided. The ticker has no response to send first,
    # so it waits for delivery before publishing. Nothing is queued unless an exam closed.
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
    due = list(
        await session.scalars(
            select(ExamSession)
            .where(
                ExamSession.status.in_([ExamStatus.PRE_ATTENDANCE, ExamStatus.MONITORING]),
                ExamSession.scheduled_end <= now,
            )
            .with_for_update(skip_locked=True)
        )
    )
    ended: list[ExamSession] = []
    for exam in due:
        # An exam that runs out before its grace window closes still has to settle the register,
        # or students who never arrived would sit in pending for ever and never be told.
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
