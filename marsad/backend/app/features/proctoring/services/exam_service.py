from __future__ import annotations

import asyncio
import secrets
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import hash_password, verify_password
from app.core.enums import (
    ExamStatus,
)
from app.core.errors import APIError
from app.core.identity.services.principal import Principal
from app.features.proctoring.models import CameraToken, ExamSession
from app.features.proctoring.repositories import camera_token_repository
from app.features.proctoring.services.event_review_service import events_for as events_for
from app.features.proctoring.services.event_review_service import review_event as review_event
from app.features.proctoring.services.exam_lifecycle_service import GraceResult as GraceResult
from app.features.proctoring.services.exam_lifecycle_service import RosterEntry as RosterEntry
from app.features.proctoring.services.exam_lifecycle_service import (
    active_exams_for as active_exams_for,
)
from app.features.proctoring.services.exam_lifecycle_service import can_manage as can_manage
from app.features.proctoring.services.exam_lifecycle_service import (
    close_grace_window as close_grace_window,
)
from app.features.proctoring.services.exam_lifecycle_service import courses_in as courses_in
from app.features.proctoring.services.exam_lifecycle_service import end_exam as end_exam
from app.features.proctoring.services.exam_lifecycle_service import (
    ended_exams_awaiting_review as ended_exams_awaiting_review,
)
from app.features.proctoring.services.exam_lifecycle_service import exam_roster as exam_roster
from app.features.proctoring.services.exam_lifecycle_service import (
    grace_closes_at as grace_closes_at,
)
from app.features.proctoring.services.exam_lifecycle_service import (
    instructor_for_section as instructor_for_section,
)
from app.features.proctoring.services.exam_lifecycle_service import load_for as load_for
from app.features.proctoring.services.exam_lifecycle_service import (
    pre_attendance_counts as pre_attendance_counts,
)
from app.features.proctoring.services.exam_lifecycle_service import (
    record_recognition as record_recognition,
)
from app.features.proctoring.services.exam_lifecycle_service import start_exam as start_exam

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


def _hash_code(code: str) -> str:
    return hash_password(code, rounds=4)


async def issue_camera_code(
    session: AsyncSession,
    exam: ExamSession,
    principal: Principal,
    *,
    label: str,
    valid_minutes: int,
    now: datetime,
) -> str:
    """Mint a pairing code for an extra room camera."""
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    camera_token_repository.add(
        session,
        CameraToken(
            exam_session_id=exam.id,
            code_hash=_hash_code(code),
            label=label,
            created_by=principal.sis_user_id,
            expires_at=now + timedelta(minutes=valid_minutes),
        ),
    )
    await camera_token_repository.flush(session)
    return code


def _first_matching(code: str, hashes: list[str]) -> int | None:
    return next((i for i, h in enumerate(hashes) if verify_password(code, h)), None)


async def redeem_camera_code(
    session: AsyncSession, code: str, *, now: datetime
) -> tuple[ExamSession, CameraToken]:
    """Exchange a pairing code for the exam it belongs to."""
    candidates = await camera_token_repository.live(session, now=now)
    hashes = [t.code_hash for t in candidates]
    index = await asyncio.to_thread(_first_matching, code, hashes)
    token = candidates[index] if index is not None else None
    if token is None:
        raise APIError(401, "invalid_camera_code", "That pairing code is not valid or has expired")

    exam = await camera_token_repository.exam_of(session, token)
    if exam is None or exam.status is ExamStatus.ENDED:
        raise APIError(409, "exam_not_active", "That exam is no longer running")
    return exam, token


async def camera_tokens_for(
    session: AsyncSession, exam: ExamSession, *, now: datetime
) -> list[CameraToken]:
    return await camera_token_repository.live_for_exam(session, exam, now=now)
