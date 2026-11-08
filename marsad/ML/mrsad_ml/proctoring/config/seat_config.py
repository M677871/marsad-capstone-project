"""Seat-zone geometry (decision D1), and the `exclusive` option (off)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeatConfig:
    """Seat-zone geometry (decision D1)."""

    #: How much of a person (or phone) box must fall inside a zone before it counts as "in" it.
    overlap: float = 0.35
    #: How strongly a new observation moves the zone. Low, because a seat does not wander.
    smoothing: float = 0.25
    #: How much of a face box must lie inside a person box for the face to be that person's.
    face_in_person: float = 0.5
    #: An option, off: count each person box in the one seat it overlaps most, instead of in
    #: every seat it overlaps enough, so a student leaning towards a neighbour is not a second
    #: person in the neighbour's seat. P-SEAT in docs/ML_PIPELINE.md.
    exclusive: bool = False


#: The person confidence a seat's conditions carry when no person box in the seat was scored.
#: Never reached in practice (a seat with nobody in it raises nothing); named so the checks never
#: hold a number of their own.
UNSCORED_PERSON_CONFIDENCE = 0.5
