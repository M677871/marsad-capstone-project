import uuid

from fastapi import Request

from app.features.proctoring.dependencies import get_camera_pair_limiter
from app.features.proctoring.dto import (
    CameraCodeRequest,
    CameraTokenResponse,
    IssuedCameraCode,
    PairCameraRequest,
    PairedCameraResponse,
)
from app.features.proctoring.services import exam_service
from app.shared.dependencies import DBSession, Now, get_app_settings
from app.shared.middleware.authorize import TeachingUser


async def issue_code(
    exam_id: uuid.UUID,
    body: CameraCodeRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> IssuedCameraCode:
    """Mint a pairing code for an extra room camera."""
    settings = get_app_settings(request)
    exam, code = await exam_service.issue_code_for(
        session,
        principal,
        exam_id,
        label=body.label,
        valid_minutes=settings.camera_code_minutes,
        now=now,
    )
    tokens = await exam_service.camera_tokens_for(session, exam, now=now)
    issued = next(token for token in tokens if token.label == body.label)
    return IssuedCameraCode(code=code, label=body.label, expires_at=issued.expires_at)


async def list_codes(
    exam_id: uuid.UUID, principal: TeachingUser, session: DBSession, now: Now
) -> list[CameraTokenResponse]:
    """The live codes for this exam."""
    exam = await exam_service.load_for(session, principal, exam_id)
    return [
        CameraTokenResponse(
            id=token.id,
            label=token.label,
            expires_at=token.expires_at,
            created_at=token.created_at,
        )
        for token in await exam_service.camera_tokens_for(session, exam, now=now)
    ]


async def pair(
    body: PairCameraRequest, session: DBSession, now: Now, request: Request
) -> PairedCameraResponse:
    """Exchange a pairing code for the exam it belongs to."""
    exam, token = await exam_service.pair_camera(
        session,
        body.code,
        limiter=get_camera_pair_limiter(request),
        client=request.client.host if request.client else "unknown",
        retry_after_seconds=get_app_settings(request).camera_pair_window_seconds,
        now=now,
    )
    return PairedCameraResponse(
        exam_id=exam.id,
        label=token.label,
        status=exam.status,
        scheduled_end=exam.scheduled_end,
    )
