"""Identity search over stored face embeddings (plan §10).

This is the database half of matching; the decision rule lives in `mrsad_ml.matching.decision`
so it can be tested without a database or a model. All access goes through the ORM, and vector
comparison uses `Vector.cosine_distance()` — see the root CLAUDE.md, "ORM-only database access".

Two filters are always applied:

* **`model_version`** — embeddings made by a different checkpoint are never compared. A cosine
  similarity between two different embedding spaces is a meaningless number that would still
  look like a confident match.
* **scope** — the university, and for attendance the section roster. A student is only ever
  matched against people who could plausibly be in the room.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from mrsad_ml import Candidate, Combine
from pgvector.sqlalchemy import Vector
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import StudentStatus
from app.core.reference.models.people import Student
from app.features.enrollment.models import EMBEDDING_DIMENSIONS, FaceEmbedding


async def best_per_student(
    session: AsyncSession,
    *,
    university_id: uuid.UUID,
    model_version: str,
    embedding: Sequence[float],
    student_ids: Sequence[uuid.UUID] | None = None,
    limit: int | None = 5,
    combine: Combine = "max",
    exclude_student_id: uuid.UUID | None = None,
    include_inactive: bool = False,
    min_similarity: float | None = None,
) -> list[Candidate]:
    """The closest students to one face, one score per student, nearest first.

    A student enrolls with several photos; `combine` (the MATCH_COMBINE setting) says how they
    become one score, exactly as `mrsad_ml.matching.scoring.student_score` computes it:

    * `"max"`: their **best** photo, so a profile with one poor capture is not penalised for
      having it;
    * `"mean"`: the average of their photos' similarities (1 - the mean cosine distance);
    * `"centroid"`: the similarity to the average of their photo vectors.

    The GROUP BY means the HNSW index cannot serve this query, which is deliberate: a roster is
    tens of people, exact search over it is fast, and it is always right. The index is there for
    when that stops being true.

    The enrollment duplicate check (`duplicates.py`) reuses this search with three options that
    recognition never sets: `exclude_student_id` (the student being enrolled is never their own
    duplicate), `include_inactive` (a re-admitted person under a new record is still one face),
    and `min_similarity` with no `limit` (every student close enough to matter, not the top few).
    """
    if combine == "centroid":
        centroid = func.avg(FaceEmbedding.embedding, type_=Vector(EMBEDDING_DIMENSIONS))
        closest = centroid.cosine_distance(list(embedding)).label("distance")
    else:
        distance = FaceEmbedding.embedding.cosine_distance(list(embedding))
        closest = (func.min(distance) if combine == "max" else func.avg(distance)).label("distance")

    statement = (
        select(FaceEmbedding.student_id, closest)
        .join(Student, Student.id == FaceEmbedding.student_id)
        .where(
            Student.university_id == university_id,
            FaceEmbedding.model_version == model_version,
        )
        .group_by(FaceEmbedding.student_id)
        .order_by(closest)
    )
    if not include_inactive:
        statement = statement.where(Student.status == StudentStatus.ACTIVE)
    if exclude_student_id is not None:
        statement = statement.where(FaceEmbedding.student_id != exclude_student_id)
    if min_similarity is not None:
        # Cosine distance is 1 - similarity.
        statement = statement.having(closest <= 1.0 - min_similarity)
    if limit is not None:
        statement = statement.limit(limit)
    if student_ids is not None:
        if not student_ids:
            return []
        statement = statement.where(FaceEmbedding.student_id.in_(list(student_ids)))

    rows = (await session.execute(statement)).all()
    # pgvector's cosine distance is 1 - cosine similarity.
    return [Candidate(student_id=row[0], similarity=1.0 - float(row[1])) for row in rows]


async def best_photo_similarities(
    session: AsyncSession,
    *,
    student_id: uuid.UUID,
    model_version: str,
    embedding: Sequence[float],
    limit: int = 2,
) -> list[float]:
    """One student's `limit` most similar enrollment photos to one face, most similar first.

    The two-photo agreement rule (`mrsad_ml.require_agreement`) reads the best two; it is asked
    only for the student a face was matched to, so the roster search itself is unchanged.
    """
    distance = FaceEmbedding.embedding.cosine_distance(list(embedding))
    rows = await session.execute(
        select(distance)
        .where(
            FaceEmbedding.student_id == student_id,
            FaceEmbedding.model_version == model_version,
        )
        .order_by(distance)
        .limit(limit)
    )
    # pgvector's cosine distance is 1 - cosine similarity.
    return [1.0 - float(value) for value in rows.scalars()]


@dataclass(frozen=True)
class StaleEnrollments:
    """Enrollments made by a checkpoint other than the one now loaded.

    They are already harmless — `best_per_student` filters on `model_version`, so they simply
    never match anyone. The danger is the silent kind: a student who looks enrolled, is not
    recognised, and nobody notices until an attendance session comes up empty. So the count is
    logged at startup and shown to the director, and re-enrolling is the only fix.
    """

    students: int
    embeddings: int

    def __bool__(self) -> bool:
        return self.embeddings > 0


async def stale_enrollments(
    session: AsyncSession, *, model_version: str, university_id: uuid.UUID | None = None
) -> StaleEnrollments:
    """How many students still carry embeddings from a different checkpoint."""
    statement = select(
        func.count(func.distinct(FaceEmbedding.student_id)), func.count(FaceEmbedding.id)
    ).where(FaceEmbedding.model_version != model_version)
    if university_id is not None:
        statement = statement.join(Student, Student.id == FaceEmbedding.student_id).where(
            Student.university_id == university_id
        )
    row = (await session.execute(statement)).one()
    return StaleEnrollments(students=int(row[0]), embeddings=int(row[1]))
