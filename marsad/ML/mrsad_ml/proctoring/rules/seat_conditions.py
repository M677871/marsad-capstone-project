from __future__ import annotations

import uuid

from mrsad_ml.proctoring.domain.event_types import (
    FACE_NOT_VISIBLE,
    MULTIPLE_PERSONS,
    PHONE_DETECTED,
)
from mrsad_ml.proctoring.domain.observation import Observation


def observations_for_seat(
    *,
    student_id: uuid.UUID,
    people_in_seat: int,
    face_visible: bool,
    phone_confidence: float | None,
    person_confidence: float,
) -> list[Observation]:
    """Turn one seat's findings in one frame into the conditions that apply to it."""
    out: list[Observation] = []
    if people_in_seat == 0:
        return out
    if not face_visible:
        out.append(Observation(student_id, FACE_NOT_VISIBLE, person_confidence))
    if people_in_seat > 1:
        out.append(Observation(student_id, MULTIPLE_PERSONS, person_confidence))
    if phone_confidence is not None:
        out.append(Observation(student_id, PHONE_DETECTED, phone_confidence))
    return out
