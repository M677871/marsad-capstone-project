"""The per-seat checks of spec §4.5, applied to one frame's detections.

Moved here from the backend (`features/proctoring/live.py`, `_watch_seats` and the arrival path)
so that the API and the evaluation harness run one implementation: what the harness scores is
what an exam runs. The backend keeps everything that touches the database or the event hub.

For each seat zone the camera knows about:

* who is in it — the person boxes overlapping the zone;
* whether a face is visible — a detected face lying inside one of those people;
* whether a phone overlaps it.

`observations_for_seat` (rules.py) turns that into the conditions that apply. A phone that
touches no seat is still reported, with no student: somebody is in the room who should not be.

`exclusive` is an option (`SeatConfig.exclusive`, off): each person box counts in the one seat it
overlaps most. `seat_keys` names every (seat, condition) a frame checked, which the watcher's
optional `clear_after` needs to tell "checked and clear" from "not checked".
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from mrsad_ml.config import SeatConfig
from mrsad_ml.proctoring.events import ALL_TYPES, PHONE_DETECTED, EventType
from mrsad_ml.proctoring.geometry import Box, containment
from mrsad_ml.proctoring.rules import Observation, observations_for_seat
from mrsad_ml.proctoring.seats import SeatMap

#: (box, confidence) as the object detector reports a person or a phone.
Scored = tuple[Box, float]


def seat_observations(
    seats: SeatMap,
    *,
    faces: Sequence[Box],
    people: Sequence[Scored],
    phones: Sequence[Scored],
    face_in_person: float = SeatConfig.face_in_person,
    exclusive: bool = SeatConfig.exclusive,
) -> list[Observation]:
    """Every condition this frame shows, per seat, plus phones that belong to no seat."""
    person_boxes = [box for box, _ in people]
    confidence_by_box = dict(people)
    assigned: dict[uuid.UUID, list[Box]] = {}
    if exclusive:
        for box in person_boxes:
            home = seats.zone_for(box)
            if home is not None:
                assigned.setdefault(home.student_id, []).append(box)

    observations: list[Observation] = []
    for zone in seats.zones.values():
        in_seat = assigned.get(zone.student_id, []) if exclusive else seats.people_in(zone, person_boxes)
        face_visible = any(
            any(containment(face, person) > face_in_person for person in in_seat) for face in faces
        )
        phone_here = max(
            (
                confidence
                for box, confidence in phones
                if containment(box, zone.box) >= seats.overlap_threshold
            ),
            default=None,
        )
        observations.extend(
            observations_for_seat(
                student_id=zone.student_id,
                people_in_seat=len(in_seat),
                face_visible=face_visible,
                phone_confidence=phone_here,
                person_confidence=max(
                    (confidence_by_box.get(box, 0.5) for box in in_seat), default=0.5
                ),
            )
        )

    # A phone or an extra person that belongs to no seat still matters: an invigilator wants to
    # know somebody is in the room who should not be. Stored with student_id NULL.
    for box, confidence in phones:
        if not seats.zones_touching(box):
            observations.append(Observation(None, PHONE_DETECTED, confidence, box))
    return observations


def seat_keys(seats: SeatMap) -> set[tuple[uuid.UUID | None, EventType]]:
    """Every (student, condition) `seat_observations` checks in a frame from this camera."""
    keys: set[tuple[uuid.UUID | None, EventType]] = {
        (student_id, event_type) for student_id in seats.zones for event_type in ALL_TYPES
    }
    keys.add((None, PHONE_DETECTED))
    return keys


def seat_box_for_face(
    face: Box, people: Sequence[Scored], *, face_in_person: float = SeatConfig.face_in_person
) -> Box | None:
    """The person box a recognised face sits inside — the box that becomes the student's seat.

    The one holding most of the face wins; None when the face is inside no person box (a valid
    recognition with no body to anchor a seat to yet).
    """
    return max(
        (box for box, _ in people if containment(face, box) > face_in_person),
        key=lambda box: containment(face, box),
        default=None,
    )
