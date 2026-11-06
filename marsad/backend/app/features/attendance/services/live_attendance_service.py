"""One camera frame, end to end (plan §9.2 step 3-4).

    JPEG bytes -> detect + embed (worker process) -> pgvector search per face
              -> accept/review/reject -> K-of-T -> attendance row + event

Everything here runs in the API process; only detection and embedding are handed to the pool.
The order matters: the database write happens **before** the event is published, so a client
that reacts to `attendance.marked` by re-reading the session always sees the row it was told
about.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime

from mrsad_ml import DECISION_CANDIDATES, Sighting, decide, require_auto_mark_level
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.inference import thresholds_from as thresholds_from
from app.core.realtime.hub import Event, EventHub
from app.features.attendance.models import AttendanceSession
from app.features.attendance.services import attendance_service
from app.features.attendance.services.live_session_registry import LiveSession
from app.features.enrollment import (
    best_per_student,
    guard_confirmed_twins,
    guard_photo_agreement,
)

logger = logging.getLogger("app.live")


@dataclass(frozen=True)
class FrameResult:
    faces: int
    marked: list[uuid.UUID]
    suggested: list[uuid.UUID]
    #: Faces that matched nobody on the roster — usually the instructor, or someone passing by.
    unmatched: int


async def process_frame(
    session: AsyncSession,
    *,
    attendance: AttendanceSession,
    live: LiveSession,
    embeddings: list[tuple[float, ...]],
    settings: Settings,
    model_version: str,
    hub: EventHub,
    now: datetime,
) -> FrameResult:
    """Turn the faces found in one frame into marks, suggestions, or nothing."""
    marked: list[uuid.UUID] = []
    suggested: list[uuid.UUID] = []
    unmatched = 0
    thresholds = thresholds_from(settings)

    for embedding in embeddings:
        candidates = await best_per_student(
            session,
            university_id=live.university_id,
            model_version=model_version,
            embedding=embedding,
            # Only this session's roster: a student cannot be marked present in a class they are
            # not enrolled in, however much they look like somebody who is.
            student_ids=live.roster_ids(),
            limit=DECISION_CANDIDATES,
            combine=settings.match_combine,
        )
        # Confirmed twins too close to tell apart go to the instructor, never to a mark.
        decision, twin = await guard_confirmed_twins(
            session, decide(candidates, thresholds), candidates, margin=settings.twin_review_margin
        )
        decision = await guard_photo_agreement(
            session,
            decision,
            embedding=embedding,
            model_version=model_version,
            thresholds=thresholds,
            enabled=settings.match_two_photo_agreement,
        )
        # Below the auto-mark level an accept is a suggestion for the instructor (R-LEVEL).
        decision = require_auto_mark_level(decision, settings.match_auto_mark_level)
        sighting = live.tracker.observe_decision(decision, now=now)

        if sighting.outcome == "marked" and sighting.student_id is not None:
            if await _record_mark(session, attendance, live, sighting, hub=hub, now=now):
                marked.append(sighting.student_id)
        elif sighting.outcome == "suggested" and sighting.student_id is not None:
            if sighting.student_id in live.dismissed:
                continue  # the instructor dismissed it for this session
            _publish_suggestion(
                live,
                sighting,
                hub=hub,
                now=now,
                twin=(twin.student_id, twin.similarity) if twin else None,
            )
            suggested.append(sighting.student_id)
        elif sighting.outcome == "ignored":
            unmatched += 1

    live.frames_processed += 1
    live.faces_seen += len(embeddings)
    return FrameResult(
        faces=len(embeddings), marked=marked, suggested=suggested, unmatched=unmatched
    )


async def _record_mark(
    session: AsyncSession,
    attendance: AttendanceSession,
    live: LiveSession,
    sighting: Sighting,
    *,
    hub: EventHub,
    now: datetime,
) -> bool:
    student_id = sighting.student_id
    assert student_id is not None  # noqa: S101 - guarded by the caller
    section_id = live.sections_by_student.get(student_id)
    if section_id is None:  # dropped between opening the session and this frame
        logger.info("ignoring a mark for %s, who is no longer on the roster", student_id)
        live.tracker.mark_externally(student_id)
        return False

    record = await attendance_service.mark_present_by_ai(
        session,
        attendance,
        student_id=student_id,
        section_id=section_id,
        confidence=sighting.confidence or sighting.similarity,
        now=now,
    )
    if record is None:  # an instructor marked them while the camera was counting
        live.tracker.mark_externally(student_id)
        return False

    await session.commit()
    live.resolve_suggestion(student_id)
    hub.publish(
        Event(
            type="attendance.marked",
            payload={
                "session_id": str(attendance.id),
                "student_id": str(student_id),
                "name": live.names.get(student_id, "unknown"),
                "section_id": str(section_id),
                "confidence": record.confidence,
                "marked_by": record.marked_by,
                "review_status": record.review_status.value,
                "at": now.isoformat(),
            },
            section_ids=live.section_ids,
            university_id=live.university_id,
        )
    )
    return True


def _publish_suggestion(
    live: LiveSession,
    sighting: Sighting,
    *,
    hub: EventHub,
    now: datetime,
    twin: tuple[uuid.UUID, float] | None = None,
) -> None:
    student_id = sighting.student_id
    assert student_id is not None  # noqa: S101 - guarded by the caller
    suggestion = live.note_suggestion(student_id, sighting.similarity, now, twin=twin)
    payload: dict[str, object] = {
        "session_id": str(live.session_id),
        "student_id": str(student_id),
        "name": suggestion.name,
        "similarity": suggestion.similarity,
        "sightings": suggestion.sightings,
        "at": now.isoformat(),
    }
    if suggestion.twin is not None:
        # Only on a confirmed twin's suggestion, so every other payload is exactly as before.
        payload["twin"] = {
            "student_id": str(suggestion.twin.student_id),
            "name": suggestion.twin.name,
            "similarity": suggestion.twin.similarity,
        }
    hub.publish(
        Event(
            type="attendance.suggestion",
            payload=payload,
            section_ids=live.section_ids,
            university_id=live.university_id,
        )
    )


def publish_session_state(
    hub: EventHub, attendance: AttendanceSession, *, present: int, now: datetime
) -> None:
    hub.publish(
        Event(
            type="attendance.session_state",
            payload={
                "session_id": str(attendance.id),
                "status": attendance.status.value,
                "present": present,
                "at": now.isoformat(),
            },
            section_ids=frozenset(attendance.section_ids),
            university_id=attendance.university_id,
        )
    )
