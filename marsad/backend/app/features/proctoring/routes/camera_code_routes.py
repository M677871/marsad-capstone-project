"""Paired room cameras: issuing and listing pairing codes, and redeeming one (spec §4.5)."""

import uuid

from fastapi import APIRouter, Request

from app.core.dependencies import DBSession, Now, TeachingUser, get_app_settings
from app.core.enums import ExamStatus
from app.core.errors import APIError
from app.features.proctoring.dependencies import get_camera_pair_limiter
from app.features.proctoring.dto import (
    CameraCodeRequest,
    CameraTokenResponse,
    IssuedCameraCode,
    PairCameraRequest,
    PairedCameraResponse,
)
from app.features.proctoring.services import exam_service

router = APIRouter(prefix="/exams", tags=["exams"])


@router.post("/{exam_id}/camera-codes", response_model=IssuedCameraCode, status_code=201)
async def issue_code(
    exam_id: uuid.UUID,
    body: CameraCodeRequest,
    principal: TeachingUser,
    session: DBSession,
    request: Request,
    now: Now,
) -> IssuedCameraCode:
    """Mint a pairing code for an extra room camera. Shown once; only a hash is kept."""
    exam = await exam_service.load_for(session, principal, exam_id)
    if exam.status is ExamStatus.ENDED:
        raise APIError(409, "exam_ended", "That exam has already ended")
    settings = get_app_settings(request)
    code = await exam_service.issue_camera_code(
        session,
        exam,
        principal,
        label=body.label,
        valid_minutes=settings.camera_code_minutes,
        now=now,
    )
    await session.commit()
    tokens = await exam_service.camera_tokens_for(session, exam, now=now)
    issued = next(token for token in tokens if token.label == body.label)
    return IssuedCameraCode(code=code, label=body.label, expires_at=issued.expires_at)


@router.get("/{exam_id}/camera-codes", response_model=list[CameraTokenResponse])
async def list_codes(
    exam_id: uuid.UUID, principal: TeachingUser, session: DBSession, now: Now
) -> list[CameraTokenResponse]:
    """The live codes for this exam. The codes themselves are not recoverable."""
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


@router.post("/pair", response_model=PairedCameraResponse)
async def pair(
    body: PairCameraRequest, session: DBSession, now: Now, request: Request
) -> PairedCameraResponse:
    """Exchange a pairing code for the exam it belongs to.

    Unauthenticated on purpose: a tablet propped on a shelf has no SIS account. The code is the
    credential, and it buys exactly one thing — the right to stream frames into one exam.
    """
    key = request.client.host if request.client else "unknown"
    limiter = get_camera_pair_limiter(request)
    if not limiter.admit(key):
        raise APIError(
            429,
            "too_many_attempts",
            "Too many pairing attempts from this device. Wait a few minutes and try again.",
            headers={"Retry-After": str(get_app_settings(request).camera_pair_window_seconds)},
        )
    exam, token = await exam_service.redeem_camera_code(session, body.code, now=now)
    limiter.reset(key)
    return PairedCameraResponse(
        exam_id=exam.id,
        label=token.label,
        status=exam.status,
        scheduled_end=exam.scheduled_end,
    )
