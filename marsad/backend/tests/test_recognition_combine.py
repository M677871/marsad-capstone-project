"""`best_per_student` scores a student exactly as `mrsad_ml.student_score` does, for every rule.

The search runs in pgvector and the reference in numpy. The evaluation harness measures with the
reference (docs/ML_PIPELINE.md, R-COMBINE), so the two must agree for its numbers to describe
the platform.
"""

import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime

import numpy as np
import pytest
from mrsad_ml import Combine, student_score
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import StudentStatus
from app.features.enrollment.repositories.embedding_repository import best_per_student
from app.models import FaceEmbedding, Student, University
from tests.fake_inference import STUB_MODEL_VERSION, vector_for

pytestmark = pytest.mark.usefixtures("clean_database")


@pytest.fixture
async def session(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        yield session


async def enroll(
    session: AsyncSession, university: University, name: str, photos: Sequence[list[float]]
) -> uuid.UUID:
    student = Student(
        university_id=university.id,
        sis_student_id=f"SIS-{name}",
        sis_user_id=f"USR-{name}",
        name=name,
        student_number=f"N-{name}",
        email=f"{name}@u.example",
        phone=None,
        status=StudentStatus.ACTIVE,
        synced_at=datetime.now(UTC),
    )
    session.add(student)
    await session.flush()
    for vector in photos:
        session.add(
            FaceEmbedding(student_id=student.id, embedding=vector, model_version=STUB_MODEL_VERSION)
        )
    await session.flush()
    return student.id


@pytest.mark.parametrize("combine", ["max", "mean", "centroid"])
async def test_the_search_scores_students_as_the_reference_does(
    session: AsyncSession, combine: Combine
) -> None:
    university = University(sis_university_id="U1", timezone="Asia/Beirut")
    session.add(university)
    await session.flush()
    # Photos far enough apart that the three rules give clearly different scores.
    photos = {
        "alice": [vector_for("alice", variant=v, spread=0.6) for v in range(1, 4)],
        "bob": [vector_for("bob", variant=v, spread=0.6) for v in range(1, 3)],
    }
    ids = {
        name: await enroll(session, university, name, vectors) for name, vectors in photos.items()
    }
    probe = vector_for("alice", variant=9, spread=0.6)

    candidates = await best_per_student(
        session,
        university_id=university.id,
        model_version=STUB_MODEL_VERSION,
        embedding=probe,
        combine=combine,
    )

    expected = {
        ids[name]: student_score(np.asarray(vectors), np.asarray(probe), combine)
        for name, vectors in photos.items()
    }
    assert [c.student_id for c in candidates] == [ids["alice"], ids["bob"]]
    for candidate in candidates:
        # pgvector stores float32; the reference is float64.
        assert candidate.similarity == pytest.approx(expected[candidate.student_id], abs=1e-5)


async def test_the_rules_really_differ_on_the_same_photos(session: AsyncSession) -> None:
    """So the agreement above is not three spellings of one number."""
    university = University(sis_university_id="U1", timezone="Asia/Beirut")
    session.add(university)
    await session.flush()
    photos = [vector_for("alice", variant=v, spread=0.6) for v in range(1, 4)]
    await enroll(session, university, "alice", photos)
    probe = vector_for("alice", variant=9, spread=0.6)

    scores = {}
    for combine in ("max", "mean", "centroid"):
        (candidate,) = await best_per_student(
            session,
            university_id=university.id,
            model_version=STUB_MODEL_VERSION,
            embedding=probe,
            combine=combine,
        )
        scores[combine] = candidate.similarity
    assert abs(scores["max"] - scores["mean"]) > 0.01
    assert abs(scores["max"] - scores["centroid"]) > 0.01
    assert abs(scores["mean"] - scores["centroid"]) > 0.01
