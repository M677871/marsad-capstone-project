from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.features.proctoring.clips.enums.clip_enums import ClipStatus
from app.features.proctoring.enums.proctoring_enums import ExamStatus
from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.proctoring.clips.dependencies.clip_runtime import ClipRuntime
    from app.features.proctoring.clips.models import ProctoringClip
    from app.features.proctoring.models import ExamSession


def require_can_watch(allowed: bool) -> None:
    """Never a student; the flagged student's own instructor and the directors."""
    if not allowed:
        raise APIError(
            403,
            "clip_not_yours",
            "Only this student's own instructor and the university's directors can watch this "
            "clip.",
        )


def found_clip(clip: ProctoringClip | None) -> ProctoringClip:
    if clip is None:
        raise APIError(404, "clip_not_found", "No clip was recorded for this flag.")
    return clip


def streamable(clip: ProctoringClip) -> str:
    """The storage key of a clip that can be played now."""
    if clip.status is ClipStatus.EXPIRED:
        raise APIError(
            410, "clip_expired", "This clip was deleted when its retention period ended."
        )
    if clip.status is ClipStatus.PROCESSING:
        raise APIError(409, "clip_processing", "This clip is still being recorded or encoded.")
    if clip.status is ClipStatus.FAILED or clip.storage_key is None:
        raise APIError(409, "clip_failed", clip.failure_reason or "This clip could not be made.")
    return clip.storage_key


def require_exam_live(exam: ExamSession) -> None:
    if exam.status is ExamStatus.ENDED:
        raise APIError(409, "exam_ended", "That exam has ended; there is no live picture to flag.")


def clips_enabled(clips: ClipRuntime | None) -> ClipRuntime:
    if clips is None or not clips.enabled:
        raise APIError(
            409, "clips_disabled", "Evidence clips are turned off, so a flag would have no clip."
        )
    return clips


def require_flag_target(student_id: uuid.UUID | None, camera_id: str | None) -> None:
    if student_id is None and camera_id is None:
        raise APIError(422, "nothing_to_flag", "Choose a seat (student) or a camera to flag.")


def require_in_exam(roster_entry_id: uuid.UUID | None) -> None:
    if roster_entry_id is None:
        raise APIError(404, "student_not_in_exam", "That student is not sitting this exam.")


def require_streaming(streaming: bool) -> None:
    if not streaming:
        raise APIError(
            409,
            "camera_not_streaming",
            "That camera is not streaming, so there is no recent picture to clip.",
        )


def require_seats(seats: Sequence[object]) -> None:
    if not seats:
        raise APIError(
            409,
            "no_seat_zone",
            "No streaming camera has placed this student in a seat yet. Flag the whole "
            "camera instead.",
        )
