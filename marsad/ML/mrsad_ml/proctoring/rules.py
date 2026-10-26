"""When a detection becomes a proctoring event (spec §4.5, decision D1).

The spec's rule is that a condition must **persist for several consecutive seconds** before it
counts — "a single bad frame never triggers anything". This module is that rule, and nothing
else: no model, no database, no clock of its own.

**Seconds, not frames.** The CPU delivers somewhere between 2 and 7 frames a second depending on
how many people are in the room, so "five frames" would mean two seconds in an empty hall and
ten in a full one. Every threshold here is a duration.

The three checks, per seat zone:

* **face not visible** — the student's person box is there but no face is inside it. The default
  duration is long on purpose: students look down to write, and a short one would flag the whole
  room for doing the exam.
* **more than one person** — two or more person boxes inside one seat.
* **phone** — a phone box overlapping the seat.

An event opens when a condition has held long enough, stays open while it continues, and closes
when it clears. After it closes there is a cooldown, so one student fidgeting with a phone does
not produce forty events.

Nothing here decides that anybody cheated. It decides that something is **worth a human
looking at** — `review_status` starts at `unreviewed` and only an instructor moves it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from mrsad_ml.proctoring.events import FACE_NOT_VISIBLE, MULTIPLE_PERSONS, PHONE_DETECTED, EventType


@dataclass(frozen=True)
class Observation:
    """What one frame said about one seat."""

    student_id: uuid.UUID | None
    event_type: EventType
    confidence: float
    #: Set when the detection could not be tied to a seat; stored on the event for the reviewer.
    camera_box: tuple[float, float, float, float] | None = None


def observations_for_seat(
    *,
    student_id: uuid.UUID,
    people_in_seat: int,
    face_visible: bool,
    phone_confidence: float | None,
    person_confidence: float,
) -> list[Observation]:
    """Turn one seat's findings in one frame into the conditions that apply to it.

    Note what is *not* here: an empty seat produces nothing. A student who has left the frame
    entirely is not "hiding their face" — there is no person box to hide behind, and flagging
    an empty chair would bury the real events.
    """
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
