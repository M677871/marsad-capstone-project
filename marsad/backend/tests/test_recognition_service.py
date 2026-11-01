"""The pgvector identity search (`services/recognition_service.py`).

Real vectors in the real `mrsad_test` database, compared with real cosine distance through the
ORM. What is being checked is the search's *scoping*, because a search that returns the right
similarity for the wrong set of people is the failure mode that matters here.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import StudentStatus
from app.features.enrollment.repositories.embedding_repository import (
    best_per_student,
    stale_enrollments,
)
from app.models import FaceEmbedding, Student, University
from tests.fake_inference import OTHER_MODEL_VERSION, STUB_MODEL_VERSION, vector_for

pytestmark = pytest.mark.usefixtures("clean_database")


@pytest.fixture
async def session(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        yield session


async def make_university(session: AsyncSession, sis_id: str = "U1") -> University:
    university = University(sis_university_id=sis_id, timezone="Asia/Beirut")
    session.add(university)
    await session.flush()
    return university


async def make_student(
    session: AsyncSession,
    university: University,
    name: str,
    *,
    status: StudentStatus = StudentStatus.ACTIVE,
) -> Student:
    from datetime import UTC, datetime

    student = Student(
        university_id=university.id,
        sis_student_id=f"SIS-{name}",
        sis_user_id=f"USR-{name}",
        name=name,
        student_number=f"N-{name}",
        email=f"{name}@u.example",
        phone=None,
        status=status,
        synced_at=datetime.now(UTC),
    )
    session.add(student)
    await session.flush()
    return student


def add_photo(
    session: AsyncSession,
    student: Student,
    identity: str,
    *,
    variant: int = 0,
    version: str = STUB_MODEL_VERSION,
) -> None:
    session.add(
        FaceEmbedding(
            student_id=student.id,
            embedding=vector_for(identity, variant=variant),
            model_version=version,
        )
    )


async def test_the_right_student_comes_first(session: AsyncSession) -> None:
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    bob = await make_student(session, university, "bob")
    add_photo(session, alice, "alice")
    add_photo(session, bob, "bob")
    await session.flush()

    candidates = await best_per_student(
        session,
        university_id=university.id,
        model_version=STUB_MODEL_VERSION,
        embedding=vector_for("alice", variant=4),
    )
    assert candidates[0].student_id == alice.id
    assert candidates[0].similarity > 0.9
    assert candidates[1].student_id == bob.id
    assert candidates[1].similarity < 0.3


async def test_a_student_scores_their_best_photo_not_their_worst(session: AsyncSession) -> None:
    """Several enrollment photos: one poor capture must not drag the student's score down."""
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    add_photo(session, alice, "alice")  # a good match for the probe
    add_photo(session, alice, "someone-else-entirely")  # a poor one
    await session.flush()

    candidates = await best_per_student(
        session,
        university_id=university.id,
        model_version=STUB_MODEL_VERSION,
        embedding=vector_for("alice"),
    )
    assert len(candidates) == 1  # one row per student, not one per photo
    assert candidates[0].similarity > 0.99


async def test_another_universitys_students_are_never_candidates(session: AsyncSession) -> None:
    """Tenants are separate: a face from one university cannot match a student in another."""
    home = await make_university(session, "U1")
    other = await make_university(session, "U2")
    theirs = await make_student(session, other, "alice")
    add_photo(session, theirs, "alice")
    await session.flush()

    assert (
        await best_per_student(
            session,
            university_id=home.id,
            model_version=STUB_MODEL_VERSION,
            embedding=vector_for("alice"),
        )
        == []
    )


async def test_embeddings_from_a_different_model_are_excluded(session: AsyncSession) -> None:
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    add_photo(session, alice, "alice", version=OTHER_MODEL_VERSION)
    await session.flush()

    assert (
        await best_per_student(
            session,
            university_id=university.id,
            model_version=STUB_MODEL_VERSION,
            embedding=vector_for("alice"),
        )
        == []
    )


async def test_inactive_students_are_not_recognised(session: AsyncSession) -> None:
    university = await make_university(session)
    gone = await make_student(session, university, "alice", status=StudentStatus.INACTIVE)
    add_photo(session, gone, "alice")
    await session.flush()

    assert (
        await best_per_student(
            session,
            university_id=university.id,
            model_version=STUB_MODEL_VERSION,
            embedding=vector_for("alice"),
        )
        == []
    )


async def test_the_search_can_be_narrowed_to_a_roster(session: AsyncSession) -> None:
    """Phase 6 passes the section roster: a student cannot be marked present in a class they
    are not enrolled in, however similar the face."""
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    bob = await make_student(session, university, "bob")
    add_photo(session, alice, "alice")
    add_photo(session, bob, "bob")
    await session.flush()

    candidates = await best_per_student(
        session,
        university_id=university.id,
        model_version=STUB_MODEL_VERSION,
        embedding=vector_for("alice"),
        student_ids=[bob.id],
    )
    assert [candidate.student_id for candidate in candidates] == [bob.id]


async def test_an_empty_roster_matches_nobody(session: AsyncSession) -> None:
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    add_photo(session, alice, "alice")
    await session.flush()

    assert (
        await best_per_student(
            session,
            university_id=university.id,
            model_version=STUB_MODEL_VERSION,
            embedding=vector_for("alice"),
            student_ids=[],
        )
        == []
    )


async def test_deleting_a_student_removes_their_biometric_data(session: AsyncSession) -> None:
    """`face_embeddings.student_id` cascades: biometric data never outlives its student."""
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    add_photo(session, alice, "alice")
    await session.flush()
    student_id: uuid.UUID = alice.id

    await session.delete(alice)
    await session.flush()

    remaining = await session.scalars(
        select(FaceEmbedding).where(FaceEmbedding.student_id == student_id)
    )
    assert list(remaining) == []


# -- stale enrollments after a checkpoint change -------------------------------------------


async def test_stale_enrollments_counts_students_and_photos(session: AsyncSession) -> None:
    """Switching checkpoint (D-ML-7) leaves everyone already enrolled unrecognisable.

    They must be counted and reported, not left for somebody to notice when an attendance
    session comes up empty.
    """
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    bob = await make_student(session, university, "bob")
    for variant in range(3):
        add_photo(session, alice, "alice", variant=variant, version=OTHER_MODEL_VERSION)
    add_photo(session, bob, "bob")  # already on the current model
    await session.flush()

    stale = await stale_enrollments(session, model_version=STUB_MODEL_VERSION)
    assert (stale.students, stale.embeddings) == (1, 3)
    assert bool(stale) is True


async def test_nothing_is_stale_when_every_embedding_matches(session: AsyncSession) -> None:
    university = await make_university(session)
    alice = await make_student(session, university, "alice")
    add_photo(session, alice, "alice")
    await session.flush()

    stale = await stale_enrollments(session, model_version=STUB_MODEL_VERSION)
    assert (stale.students, stale.embeddings) == (0, 0)
    assert bool(stale) is False


async def test_stale_enrollments_can_be_scoped_to_one_university(session: AsyncSession) -> None:
    home = await make_university(session, "U1")
    other = await make_university(session, "U2")
    mine = await make_student(session, home, "alice")
    theirs = await make_student(session, other, "bob")
    add_photo(session, mine, "alice", version=OTHER_MODEL_VERSION)
    add_photo(session, theirs, "bob", version=OTHER_MODEL_VERSION)
    await session.flush()

    scoped = await stale_enrollments(
        session, model_version=STUB_MODEL_VERSION, university_id=home.id
    )
    assert (scoped.students, scoped.embeddings) == (1, 1)
    everywhere = await stale_enrollments(session, model_version=STUB_MODEL_VERSION)
    assert everywhere.students == 2
