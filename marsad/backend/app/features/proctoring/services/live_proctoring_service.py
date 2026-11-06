"""One exam-camera frame, end to end (spec §4.5, plan §9.3).

    JPEG -> faces (MTCNN) + people/phones (YOLO)
         -> pre-attendance: recognise arrivals, anchor seat zones
         -> monitoring:     per-seat checks -> persistence -> proctoring events

The two halves share the same detections. During the grace window the point is *who is here*;
after it closes the point is *what is happening in each seat*. Face detection keeps running
after the window closes because "face not visible" needs to know whether a face is there — but
the expensive part, matching those faces against the roster, stops once everyone is accounted
for.

Nothing in this file decides that anybody cheated. It decides that something is worth a human
looking at, and every event it writes starts at `unreviewed`.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from mrsad_ml import (
    DECISION_CANDIDATES,
    Durations,
    decide,
    require_auto_mark_level,
    seat_box_for_face,
    seat_observations,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.enums import ExamStatus, ProctoringEventType
from app.core.inference import thresholds_from
from app.core.realtime.hub import Event, EventHub
from app.features.enrollment import best_per_student, guard_photo_agreement
from app.features.proctoring.clips.dependencies.clip_runtime import ClipRuntime
from app.features.proctoring.clips.services import clip_hooks
from app.features.proctoring.models import ExamSession, ProctoringEvent
from app.features.proctoring.repositories import event_repository
from app.features.proctoring.services import exam_service
from app.features.proctoring.services.live_exam_registry import CameraView, LiveExam

logger = logging.getLogger("app.proctoring")


@dataclass(frozen=True)
class ExamFrameResult:
    faces: int
    people: int
    phones: int
    arrived: list[uuid.UUID] = field(default_factory=list)
    events_opened: int = 0
    events_closed: int = 0
    #: Seats being watched but not yet persistent enough to report.
    pending: int = 0


def durations_from(settings: Settings) -> Durations:
    return Durations(
        face_not_visible=settings.proctor_face_not_visible_seconds,
        multiple_persons=settings.proctor_multiple_persons_seconds,
        phone_detected=settings.proctor_phone_seconds,
        cooldown=settings.proctor_cooldown_seconds,
    )


async def process_exam_frame(
    session: AsyncSession,
    *,
    exam: ExamSession,
    live: LiveExam,
    camera_id: str,
    faces: list[tuple[tuple[float, float, float, float], float, tuple[float, ...]]],
    people: list[tuple[tuple[float, float, float, float], float]],
    phones: list[tuple[tuple[float, float, float, float], float]],
    settings: Settings,
    model_version: str,
    hub: EventHub,
    now: datetime,
    clips: ClipRuntime | None = None,
) -> ExamFrameResult:
    """Turn one frame from one camera into arrivals and/or proctoring events."""
    view = live.view(camera_id)
    view.frames += 1
    live.frames_processed += 1
    live.faces_seen += len(faces)
    live.people_seen += len(people)

    person_boxes = [box for box, _ in people]
    view.tracker.update(person_boxes, now=now)

    arrived: list[uuid.UUID] = []
    if exam.status is ExamStatus.PRE_ATTENDANCE:
        arrived = await _recognise_arrivals(
            session,
            exam=exam,
            live=live,
            view=view,
            faces=faces,
            people=people,
            settings=settings,
            model_version=model_version,
            hub=hub,
            now=now,
        )

    opened = closed = pending = 0
    if exam.status is ExamStatus.MONITORING:
        opened, closed, pending = await _watch_seats(
            session,
            exam=exam,
            live=live,
            camera_id=camera_id,
            faces=faces,
            people=people,
            phones=phones,
            hub=hub,
            now=now,
            clips=clips,
        )

    return ExamFrameResult(
        faces=len(faces),
        people=len(people),
        phones=len(phones),
        arrived=arrived,
        events_opened=opened,
        events_closed=closed,
        pending=pending,
    )


async def _recognise_arrivals(
    session: AsyncSession,
    *,
    exam: ExamSession,
    live: LiveExam,
    view: CameraView,
    faces: list[tuple[tuple[float, float, float, float], float, tuple[float, ...]]],
    people: list[tuple[tuple[float, float, float, float], float]],
    settings: Settings,
    model_version: str,
    hub: EventHub,
    now: datetime,
) -> list[uuid.UUID]:
    """Match faces against the roster and anchor each recognised student's seat."""
    thresholds = thresholds_from(settings)
    looking_for = live.unrecognised()
    arrived: list[uuid.UUID] = []

    for face_box, _probability, embedding in faces:
        # A seat is anchored on any recognition, including of somebody already known — that is
        # how a zone follows a student who moved seats.
        candidates = await best_per_student(
            session,
            university_id=live.university_id,
            model_version=model_version,
            embedding=list(embedding),
            student_ids=live.roster_ids(),
            limit=DECISION_CANDIDATES,
            combine=settings.match_combine,
        )
        decision = await guard_photo_agreement(
            session,
            decide(candidates, thresholds),
            embedding=list(embedding),
            model_version=model_version,
            thresholds=thresholds,
            enabled=settings.match_two_photo_agreement,
        )
        # An arrival is recorded only at or above the auto-mark level (R-LEVEL).
        decision = require_auto_mark_level(decision, settings.match_auto_mark_level)
        if decision.outcome != "accept" or decision.student_id is None:
            continue

        student_id = decision.student_id
        # The person box this face sits inside becomes the seat (D1). Without one, the face is
        # still a valid recognition — it just has no body to anchor a zone to yet.
        containing = seat_box_for_face(face_box, people)
        if containing is not None:
            view.seats.anchor(student_id, containing, now=now)

        if student_id in live.recognised or student_id not in looking_for:
            continue

        row = await exam_service.record_recognition(
            session, exam, student_id=student_id, confidence=decision.similarity, now=now
        )
        if row is None:
            continue
        live.recognised.add(student_id)
        arrived.append(student_id)
        await session.commit()
        hub.publish(
            Event(
                type="exam.pre_attendance",
                payload={
                    "exam_id": str(exam.id),
                    "student_id": str(student_id),
                    "name": live.names.get(student_id, "unknown"),
                    "confidence": decision.similarity,
                    "at": now.isoformat(),
                },
                section_ids=live.section_ids,
                university_id=live.university_id,
            )
        )
    return arrived


async def _watch_seats(
    session: AsyncSession,
    *,
    exam: ExamSession,
    live: LiveExam,
    camera_id: str,
    faces: list[tuple[tuple[float, float, float, float], float, tuple[float, ...]]],
    people: list[tuple[tuple[float, float, float, float], float]],
    phones: list[tuple[tuple[float, float, float, float], float]],
    hub: EventHub,
    now: datetime,
    clips: ClipRuntime | None = None,
) -> tuple[int, int, int]:
    """Run the three §4.5 checks over every seat this camera knows about."""
    view = live.view(camera_id)
    # The checks themselves are mrsad_ml's (proctoring/checks.py), so the evaluation harness
    # scores exactly what an exam runs.
    observations = seat_observations(
        view.seats, faces=[box for box, _, _ in faces], people=people, phones=phones
    )

    outcome = live.watcher.observe(observations, now=now)

    for opened in outcome.opened:
        event = ProctoringEvent(
            exam_session_id=exam.id,
            student_id=opened.student_id,
            camera_id=camera_id,
            event_type=ProctoringEventType(opened.event_type),
            confidence=opened.confidence,
            timestamp=opened.started_at,
            details={
                "held_seconds": round(opened.held_seconds, 1),
                "camera": view.label,
            },
        )
        event_repository.add(session, event)
        await event_repository.flush(session)
        await session.commit()
        hub.publish(
            Event(
                type="proctoring.event",
                payload={
                    "exam_id": str(exam.id),
                    "event_id": str(event.id),
                    "student_id": str(opened.student_id) if opened.student_id else None,
                    "name": live.names.get(opened.student_id, "unidentified")
                    if opened.student_id
                    else "unidentified",
                    "event_type": opened.event_type,
                    "confidence": opened.confidence,
                    "camera": view.label,
                    "at": opened.started_at.isoformat(),
                },
                section_ids=live.section_ids,
                university_id=live.university_id,
            )
        )
        # Only now, with the event stored and announced, does its evidence clip start: the
        # live alert never waits for a clip (features/proctoring/clips).
        seat = view.seats.zones.get(opened.student_id) if opened.student_id else None
        await clip_hooks.on_event_opened(
            clips, exam=exam, event=event, zone=seat.box if seat is not None else None
        )

    for ended in outcome.closed:
        await _close_event(session, exam, ended.student_id, ended.event_type, ended.ended_at)
        clip_hooks.on_event_closed(
            clips,
            exam_id=exam.id,
            student_id=ended.student_id,
            event_type=ended.event_type,
            cleared_at=ended.ended_at,
            now=now,
        )

    return len(outcome.opened), len(outcome.closed), outcome.pending


async def _close_event(
    session: AsyncSession,
    exam: ExamSession,
    student_id: uuid.UUID | None,
    event_type: str,
    ended_at: datetime,
) -> None:
    """Stamp the open event for this (student, type) as finished."""
    event = await event_repository.open_for(session, exam, student_id, event_type)
    if event is not None:
        event.ended_at = ended_at
        await session.commit()


def publish_exam_state(
    hub: EventHub, exam: ExamSession, *, present: int, absent: int, now: datetime
) -> None:
    hub.publish(
        Event(
            type="exam.state",
            payload={
                "exam_id": str(exam.id),
                "status": exam.status.value,
                "present": present,
                "absent": absent,
                "at": now.isoformat(),
            },
            section_ids=frozenset(exam.course_section_ids),
            university_id=exam.university_id,
        )
    )
