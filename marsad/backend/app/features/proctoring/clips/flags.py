""" "Flag incident": the instructor's own flag, for anything the model cannot detect.

In the live monitor an instructor can flag a **seat** (a student the cameras have placed) or a
**whole camera**. Either way it becomes a proctoring event of type `instructor_flag` with a clip
built from that camera's buffer: the pre-roll before the press and the post-roll after it.

It is an event like any other in every way that matters: it starts `unreviewed`, it is reviewed
with Confirm or Dismiss, its clip follows the same retention and access rules, and it is never
pushed anywhere. It differs in two honest ways: it has **no confidence** (a person's judgement is
not a model score), and it names **who raised it** (`flagged_by`).

The flag's moment is the newest frame that camera had sent when the button was pressed — the
picture the instructor's press refers to — so the clip lines up with the buffer by construction.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ExamStatus, ProctoringEventType
from app.core.errors import APIError
from app.core.identity.principal import Principal
from app.core.realtime.hub import Event, EventHub
from app.core.reference.people import Student
from app.features.proctoring.clips import service
from app.features.proctoring.clips.models import ProctoringClip
from app.features.proctoring.clips.runtime import ClipRuntime
from app.features.proctoring.live_state import LiveExam
from app.features.proctoring.models import (
    CameraToken,
    ExamPreAttendance,
    ExamSession,
    ProctoringEvent,
)

PAIRED_PREFIX = "paired:"


@dataclass(frozen=True)
class CameraFeed:
    camera_id: str
    label: str


async def camera_feeds(
    session: AsyncSession, exam: ExamSession, clips: ClipRuntime | None
) -> list[CameraFeed]:
    """The cameras streaming into this exam right now, named the way the instructor named them."""
    if clips is None or not clips.enabled:
        return []
    streaming = [
        camera
        for camera in clips.buffers.cameras(exam.id)
        if clips.recorder.latest_frame_time(exam.id, camera) is not None
    ]
    paired_ids = []
    for camera in streaming:
        if camera.startswith(PAIRED_PREFIX):
            try:
                paired_ids.append(uuid.UUID(camera.removeprefix(PAIRED_PREFIX)))
            except ValueError:
                continue
    labels: dict[uuid.UUID, str] = {}
    if paired_ids:
        labels = {
            token_id: label
            for token_id, label in (
                await session.execute(
                    select(CameraToken.id, CameraToken.label).where(
                        CameraToken.id.in_(paired_ids), CameraToken.exam_session_id == exam.id
                    )
                )
            ).tuples()
        }
    feeds = []
    for camera in streaming:
        if camera.startswith(PAIRED_PREFIX):
            try:
                label = labels.get(uuid.UUID(camera.removeprefix(PAIRED_PREFIX)), "Paired camera")
            except ValueError:
                label = "Paired camera"
        else:
            label = "Exam page camera"
        feeds.append(CameraFeed(camera_id=camera, label=label))
    return feeds


def seated_students(live: LiveExam | None, clips: ClipRuntime | None) -> list[uuid.UUID]:
    """Students some streaming camera has placed in a seat: the ones a seat flag can crop to."""
    if live is None or clips is None or not clips.enabled:
        return []
    seated: set[uuid.UUID] = set()
    for camera_id, view in live.cameras.items():
        if clips.recorder.latest_frame_time(live.exam_id, camera_id) is not None:
            seated.update(view.seats.zones)
    return sorted(seated)


@dataclass(frozen=True)
class Flagged:
    event: ProctoringEvent
    clip: ProctoringClip
    student_name: str | None


async def flag_incident(
    session: AsyncSession,
    clips: ClipRuntime | None,
    principal: Principal,
    exam: ExamSession,
    live: LiveExam | None,
    *,
    student_id: uuid.UUID | None,
    camera_id: str | None,
    note: str | None,
) -> Flagged:
    """Create the instructor's event and start its clip. The caller commits, then announces."""
    if exam.status is ExamStatus.ENDED:
        raise APIError(409, "exam_ended", "That exam has ended; there is no live picture to flag.")
    if clips is None or not clips.enabled:
        raise APIError(
            409, "clips_disabled", "Evidence clips are turned off, so a flag would have no clip."
        )
    if student_id is None and camera_id is None:
        raise APIError(422, "nothing_to_flag", "Choose a seat (student) or a camera to flag.")

    student_name: str | None = None
    if student_id is not None:
        on_roster = await session.scalar(
            select(ExamPreAttendance.id).where(
                ExamPreAttendance.exam_session_id == exam.id,
                ExamPreAttendance.student_id == student_id,
            )
        )
        if on_roster is None:
            raise APIError(404, "student_not_in_exam", "That student is not sitting this exam.")
        student = await session.get(Student, student_id)
        student_name = student.name if student is not None else None

    def streaming(camera: str) -> bool:
        return clips.recorder.latest_frame_time(exam.id, camera) is not None

    if camera_id is not None and not streaming(camera_id):
        raise APIError(
            409,
            "camera_not_streaming",
            "That camera is not streaming, so there is no recent picture to clip.",
        )

    zone = None
    if student_id is not None:
        seats = [
            (view.seats.zones[student_id], name)
            for name, view in (live.cameras.items() if live is not None else [])
            if student_id in view.seats.zones
            and streaming(name)
            and (camera_id is None or name == camera_id)
        ]
        if not seats:
            raise APIError(
                409,
                "no_seat_zone",
                "No streaming camera has placed this student in a seat yet. Flag the whole "
                "camera instead.",
            )
        seat, camera_id = max(seats, key=lambda pair: pair[0].last_confirmed)
        zone = seat.box
    assert camera_id is not None  # noqa: S101 - one of the two was given, or a seat chose it

    at = clips.recorder.latest_frame_time(exam.id, camera_id)
    assert at is not None  # noqa: S101 - streaming() above
    label = (
        live.cameras[camera_id].label
        if live is not None and camera_id in live.cameras
        else camera_id
    )
    event = ProctoringEvent(
        exam_session_id=exam.id,
        student_id=student_id,
        camera_id=camera_id,
        event_type=ProctoringEventType.INSTRUCTOR_FLAG,
        confidence=None,
        timestamp=at,
        ended_at=at,
        flagged_by=principal.sis_user_id,
        details={"camera": label, **({"note": note} if note else {})},
    )
    session.add(event)
    await session.flush()

    recording = clips.recorder.flag(
        exam_id=exam.id,
        camera_id=camera_id,
        event_id=event.id,
        student_id=student_id,
        zone=zone,
        at=at,
    )
    clip = service.new_clip_row(
        event,
        recording_id=recording.id,
        camera_id=camera_id,
        scope=service.scope_of(recording),
        retention=clips.retention,
    )
    session.add(clip)
    await session.flush()
    return Flagged(event=event, clip=clip, student_name=student_name)


def publish_flag(hub: EventHub, exam: ExamSession, flagged: Flagged) -> None:
    """Announce it exactly as the pipeline announces its own events."""
    event = flagged.event
    hub.publish(
        Event(
            type="proctoring.event",
            payload={
                "exam_id": str(exam.id),
                "event_id": str(event.id),
                "student_id": str(event.student_id) if event.student_id else None,
                "name": flagged.student_name or "unidentified",
                "event_type": event.event_type.value,
                "confidence": None,
                "camera": event.details.get("camera"),
                "at": event.timestamp.isoformat(),
            },
            section_ids=frozenset(exam.course_section_ids),
            university_id=exam.university_id,
        )
    )
