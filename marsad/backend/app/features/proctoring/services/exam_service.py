from __future__ import annotations

import asyncio
import secrets
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import Row
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth import hash_password, verify_password
from app.features.proctoring.models import CameraToken, ExamPreAttendance, ExamSession
from app.features.proctoring.repositories import (
    camera_token_repository,
    exam_repository,
    pre_attendance_repository,
    reference_repository,
)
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
from app.features.proctoring.services.exam_lifecycle_service import managed_exam as managed_exam
from app.features.proctoring.services.exam_lifecycle_service import (
    pre_attendance_counts as pre_attendance_counts,
)
from app.features.proctoring.services.exam_lifecycle_service import (
    record_recognition as record_recognition,
)
from app.features.proctoring.services.exam_lifecycle_service import start_exam as start_exam
from app.features.proctoring.validators import (
    active_exam,
    found_camera_token,
    require_pairing_admitted,
    require_running,
)
from app.features.reference import CourseSection, Student
from app.shared.middleware.authenticate import Principal
from app.shared.rate_limit import FailureRateLimiter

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
    token = found_camera_token(candidates[index] if index is not None else None)

    exam = active_exam(await camera_token_repository.exam_of(session, token))
    return exam, token


async def camera_tokens_for(
    session: AsyncSession, exam: ExamSession, *, now: datetime
) -> list[CameraToken]:
    return await camera_token_repository.live_for_exam(session, exam, now=now)


async def launch(
    session: AsyncSession,
    principal: Principal,
    *,
    section_ids: list[uuid.UUID],
    duration_minutes: int,
    grace_minutes: int,
    now: datetime,
) -> ExamSession:
    """Start an exam over one or more sections, and save it."""
    exam = await start_exam(
        session,
        principal,
        section_ids=section_ids,
        duration_minutes=duration_minutes,
        grace_minutes=grace_minutes,
        now=now,
    )
    await session.commit()
    return exam


async def issue_code_for(
    session: AsyncSession,
    principal: Principal,
    exam_id: uuid.UUID,
    *,
    label: str,
    valid_minutes: int,
    now: datetime,
) -> tuple[ExamSession, str]:
    """Mint and save a pairing code for an extra room camera of a running exam."""
    exam = await load_for(session, principal, exam_id)
    require_running(exam)
    code = await issue_camera_code(
        session, exam, principal, label=label, valid_minutes=valid_minutes, now=now
    )
    await session.commit()
    return exam, code


async def pair_camera(
    session: AsyncSession,
    code: str,
    *,
    limiter: FailureRateLimiter,
    client: str,
    retry_after_seconds: int,
    now: datetime,
) -> tuple[ExamSession, CameraToken]:
    """A device exchanges its code for the exam; the limiter counts on arrival (D-SEC-1)."""
    require_pairing_admitted(limiter.admit(client), retry_after_seconds)
    exam, token = await redeem_camera_code(session, code, now=now)
    limiter.reset(client)
    return exam, token


async def exam_by_id(session: AsyncSession, exam_id: uuid.UUID) -> ExamSession | None:
    return await exam_repository.get(session, exam_id)


async def sections_of(session: AsyncSession, exam: ExamSession) -> Sequence[CourseSection]:
    return await reference_repository.sections_by_ids(session, exam.course_section_ids)


async def students_of(
    session: AsyncSession, exam: ExamSession
) -> Sequence[Row[tuple[ExamPreAttendance, Student]]]:
    """Each pre-attendance row of the exam with its student."""
    return await pre_attendance_repository.with_students(session, exam)


async def detected_student_ids(session: AsyncSession, exam: ExamSession) -> set[uuid.UUID]:
    """Who has already been recognised in this exam."""
    return await pre_attendance_repository.detected_student_ids(session, exam)


async def student(session: AsyncSession, student_id: uuid.UUID) -> Student | None:
    return await reference_repository.student(session, student_id)
