from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.proctoring.clips.dependencies.clip_runtime import ClipRuntime
from app.features.proctoring.clips.models import ProctoringClip
from app.features.proctoring.clips.repositories import clip_repository
from app.features.proctoring.clips.services import clip_service as service
from app.features.proctoring.clips.validators import (
    clips_enabled,
    require_exam_live,
    require_flag_target,
    require_in_exam,
    require_seats,
    require_streaming,
)
from app.features.proctoring.enums.proctoring_enums import ProctoringEventType
from app.features.proctoring.models import (
    ExamSession,
    ProctoringEvent,
)
from app.features.proctoring.repositories import (
    camera_token_repository,
    event_repository,
    pre_attendance_repository,
    reference_repository,
)
from app.features.proctoring.services.live_exam_registry import LiveExam
from app.shared.event_hub import Event, EventHub
from app.shared.middleware.authenticate import Principal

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
        labels = await camera_token_repository.labels(session, exam, paired_ids)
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
    """Create the instructor's event and start its clip."""
    require_exam_live(exam)
    clips = clips_enabled(clips)
    require_flag_target(student_id, camera_id)

    student_name: str | None = None
    if student_id is not None:
        require_in_exam(await pre_attendance_repository.roster_entry_id(session, exam, student_id))
        student = await reference_repository.student(session, student_id)
        student_name = student.name if student is not None else None

    def streaming(camera: str) -> bool:
        return clips.recorder.latest_frame_time(exam.id, camera) is not None

    require_streaming(camera_id is None or streaming(camera_id))

    zone = None
    if student_id is not None:
        seats = [
            (view.seats.zones[student_id], name)
            for name, view in (live.cameras.items() if live is not None else [])
            if student_id in view.seats.zones
            and streaming(name)
            and (camera_id is None or name == camera_id)
        ]
        require_seats(seats)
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
    event_repository.add(session, event)
    await event_repository.flush(session)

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
    clip_repository.add(session, clip)
    await clip_repository.flush(session)
    await session.commit()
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
