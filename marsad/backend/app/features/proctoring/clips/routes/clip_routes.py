"""Evidence clip endpoints: the policy, a clip's metadata, its stream, and "Flag incident".

Every endpoint takes the same SIS bearer token as the rest of the API (`TeachingUser`: students
are refused before anything else runs) and checks the clip's own access rule on the server
(service.load_watchable). **There is no public URL and no long-lived link**: the stream is
`GET .../clip/stream` with the caller's `Authorization` header, answered with HTTP ranges so a
player can seek, and every request that serves bytes is written to the access log.

The UI fetches the clip with its token in a header — never in the URL, the same rule as the
WebSockets (D-ATT-3) — and plays it from a local `blob:` URL that dies with the page.
"""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Request, status
from fastapi.responses import StreamingResponse

from app.core.dependencies import DBSession, Now, TeachingUser, get_app_settings
from app.core.enums import ClipStatus
from app.core.errors import APIError
from app.features.proctoring.clips.dto import (
    ClipPolicyResponse,
    ClipResponse,
    FlagIncidentRequest,
)
from app.features.proctoring.clips.jobs.clip_worker import publish_clip_state
from app.features.proctoring.clips.services import clip_service as service
from app.features.proctoring.clips.services import flag_service as flags
from app.features.proctoring.clips.services.ports import ClipMissingError
from app.features.proctoring.clips.validators.range_header import (
    ByteRange,
    RangeNotSatisfiableError,
    parse_range,
)
from app.features.proctoring.dependencies import get_clip_runtime, get_live_exams
from app.features.proctoring.dto import ProctoringEventResponse
from app.features.proctoring.services import exam_service
from app.features.proctoring.services.live_exam_registry import LiveExamRegistry

router = APIRouter(tags=["exams"])


def stream_path(exam_id: uuid.UUID, event_id: uuid.UUID) -> str:
    return f"/api/exams/{exam_id}/events/{event_id}/clip/stream"


@router.get("/proctoring/clip-policy", response_model=ClipPolicyResponse)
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


@router.get("/exams/{exam_id}/events/{event_id}/clip", response_model=ClipResponse)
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


@router.get(
    "/exams/{exam_id}/events/{event_id}/clip/stream",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"video/mp4": {}}, "description": "The whole clip"},
        206: {"content": {"video/mp4": {}}, "description": "The requested byte range"},
        410: {"description": "Deleted by the retention policy"},
        416: {"description": "The range starts past the end of the clip"},
    },
)
async def clip_stream(
    exam_id: uuid.UUID,
    event_id: uuid.UUID,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> StreamingResponse:
    """The video itself, with HTTP Range support so a player can seek. Every request is logged."""
    _exam, _event, clip = await service.load_watchable(session, principal, exam_id, event_id)
    if clip.status is ClipStatus.EXPIRED:
        raise APIError(
            410, "clip_expired", "This clip was deleted when its retention period ended."
        )
    if clip.status is ClipStatus.PROCESSING:
        raise APIError(409, "clip_processing", "This clip is still being recorded or encoded.")
    if clip.status is ClipStatus.FAILED or clip.storage_key is None:
        raise APIError(409, "clip_failed", clip.failure_reason or "This clip could not be made.")

    storage = get_clip_runtime(request).storage
    key = clip.storage_key
    try:
        size = await asyncio.to_thread(storage.size, key)
    except ClipMissingError as exc:
        raise APIError(410, "clip_missing", "This clip's video is no longer stored.") from exc
    try:
        requested = parse_range(request.headers.get("range"), size)
    except RangeNotSatisfiableError as exc:
        raise APIError(
            416,
            "range_not_satisfiable",
            "That byte range is outside the clip.",
            headers={"Content-Range": f"bytes */{size}"},
        ) from exc
    served = requested or ByteRange(start=0, end=size - 1)

    await service.log_access(session, clip, principal, served, now=now)
    await session.commit()

    try:
        chunks = await asyncio.to_thread(storage.read, key, served.start, served.end)
    except ClipMissingError as exc:
        raise APIError(410, "clip_missing", "This clip's video is no longer stored.") from exc
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(served.length),
        # Evidence is never cached by a browser or anything in between (the security headers
        # say no-store too; stated here so the stream is safe even without them).
        "Cache-Control": "no-store, private",
    }
    if requested is not None:
        headers["Content-Range"] = requested.content_range(size)
    return StreamingResponse(
        chunks,
        status_code=status.HTTP_206_PARTIAL_CONTENT
        if requested is not None
        else status.HTTP_200_OK,
        media_type="video/mp4",
        headers=headers,
    )


@router.post(
    "/exams/{exam_id}/flags",
    response_model=ProctoringEventResponse,
    status_code=status.HTTP_201_CREATED,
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
    await session.commit()
    flags.publish_flag(clips.hub, exam, flagged)
    publish_clip_state(clips.hub, exam, [flagged.clip])
    view = service.ClipView(
        clip=flagged.clip,
        can_watch=await service.can_watch(session, principal, exam, flagged.event),
    )
    return ProctoringEventResponse.from_event(
        flagged.event, student_name=flagged.student_name, clip=view
    )
