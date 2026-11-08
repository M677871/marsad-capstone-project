"""One student's score for one face: their best similarity across their enrollment photos."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """One student's best similarity across all of their enrolment photos."""

    student_id: uuid.UUID
    similarity: float
