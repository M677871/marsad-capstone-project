"""Which person box a recognised face anchors: the box that becomes the student's seat (D1)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from mrsad_ml.proctoring.config.seat_config import SeatConfig
from mrsad_ml.proctoring.domain.box_geometry import Box, containment

if TYPE_CHECKING:
    from mrsad_ml.proctoring.rules.seat_checks import Scored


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
