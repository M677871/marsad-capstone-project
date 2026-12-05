from __future__ import annotations

import uuid

from fastapi import Request, status
from fastapi.responses import StreamingResponse

from app.features.proctoring.clips.dto import (
    ClipPolicyResponse,
    ClipResponse,
    FlagIncidentRequest,
)
from app.features.proctoring.clips.jobs.clip_worker import publish_clip_state
from app.features.proctoring.clips.services import clip_service as service
from app.features.proctoring.clips.services import flag_service as flags
from app.features.proctoring.dependencies import get_clip_runtime, get_live_exams
from app.features.proctoring.dto import ProctoringEventResponse
from app.features.proctoring.services import exam_service
from app.features.proctoring.services.live_exam_registry import LiveExamRegistry
from app.shared.dependencies import DBSession, Now, get_app_settings
from app.shared.middleware.authorize import TeachingUser


def stream_path(exam_id: uuid.UUID, event_id: uuid.UUID) -> str:
    return f"/api/exams/{exam_id}/events/{event_id}/clip/stream"


async def clip_policy(principal: TeachingUser, request: Request) -> ClipPolicyResponse:
    """What is recorded, and for how long: the exam start screen shows this, never a constant."""
    clips = get_clip_runtime(request)
    settings = get_app_settings(request)
    return ClipPolicyResponse(
        enabled=clips.enabled,
        encoder_available=clips.encoder_available,
        scope=clips.policy.scope,
        pre_roll_seconds=settings.clip_pre_roll_seconds,
        post_roll_seconds=settings.clip_post_roll_seconds,
        max_seconds=settings.clip_max_seconds,
        retention_dismissed_days=settings.clip_retention_dismissed_days,
        retention_kept_days=settings.clip_retention_kept_days,
    )


async def clip_metadata(
    exam_id: uuid.UUID, event_id: uuid.UUID, principal: TeachingUser, session: DBSession
) -> ClipResponse:
    """One flag's clip: its state, where the moment is, how long it is kept."""
    exam, event, clip = await service.load_watchable(session, principal, exam_id, event_id)
    return ClipResponse.from_view(
        service.ClipView(clip=clip, can_watch=True),
        exam_id=exam.id,
        stream_path=stream_path(exam.id, event.id),
    )


async def clip_stream(
    exam_id: uuid.UUID,
    event_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> StreamingResponse:
    """The video itself, with HTTP Range support so a player can seek."""
    clip = await service.open_stream(
        session,
        principal,
        exam_id,
        event_id,
        storage=get_clip_runtime(request).storage,
        range_header=request.headers.get("range"),
        now=now,
    )
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(clip.served.length),
        "Cache-Control": "no-store, private",
    }
    if clip.requested is not None:
        headers["Content-Range"] = clip.requested.content_range(clip.size)
    return StreamingResponse(
        clip.chunks,
        status_code=status.HTTP_206_PARTIAL_CONTENT
        if clip.requested is not None
        else status.HTTP_200_OK,
        media_type="video/mp4",
        headers=headers,
    )


async def flag_incident(
    exam_id: uuid.UUID,
    body: FlagIncidentRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
) -> ProctoringEventResponse:
    """ "Flag incident" on a seat or a camera: an instructor_flag event with its own clip."""
    exam = await exam_service.load_for(session, principal, exam_id)
    live = get_live_exams(request)
    assert isinstance(live, LiveExamRegistry)  # noqa: S101 - set in create_app
    clips = get_clip_runtime(request)
    flagged = await flags.flag_incident(
        session,
        clips,
        principal,
        exam,
        live.get(exam.id),
        student_id=body.student_id,
        camera_id=body.camera_id,
        note=body.note,
    )
    flags.publish_flag(clips.hub, exam, flagged)
    publish_clip_state(clips.hub, exam, [flagged.clip])
    view = service.ClipView(
        clip=flagged.clip,
        can_watch=await service.can_watch(session, principal, exam, flagged.event),
    )
    return ProctoringEventResponse.from_event(
        flagged.event, student_name=flagged.student_name, clip=view
    )
