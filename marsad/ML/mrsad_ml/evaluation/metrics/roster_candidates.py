"""`best_per_student` in numpy: each roster student's score for one query, nearest first."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from mrsad_ml.evaluation.metrics.enrollment_gallery import Enrolled
from mrsad_ml.recognition.config.matching_config import Combine
from mrsad_ml.recognition.domain.candidate import Candidate
from mrsad_ml.recognition.rules.student_scoring import student_score


def candidates_for(
    query: np.ndarray,
    roster: Sequence[Enrolled],
    vectors: np.ndarray,
    limit: int,
    combine: Combine = "max",
) -> list[Candidate]:
    """`best_per_student`: each student's score (rules/student_scoring), nearest first,
    `limit` kept."""
    scored = [
        Candidate(
            student.student_id, student_score(vectors[list(student.enrollment)], query, combine)
        )
        for student in roster
    ]
    scored.sort(key=lambda candidate: candidate.similarity, reverse=True)
    return scored[:limit]
