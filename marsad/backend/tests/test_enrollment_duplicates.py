"""One face, one identity: the same person must not be enrolled under two student records.

Run against the real `mrsad_test` pgvector database. Photos are synthetic: a `VectorPool` maps
each photo's bytes to a vector built with a chosen cosine similarity to another, so every tier
boundary can be placed exactly (same photo, same person, twins, siblings, strangers). The
thresholds are the settings' own: MATCH_ACCEPT 0.47, MATCH_REVIEW 0.39,
DUPLICATE_SAME_IMAGE_SIMILARITY 0.97.
"""

import asyncio
import math
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.enums import StudentStatus
from app.core.inference import FaceVector, PhotoFaces
from app.features.enrollment.services.duplicate_service import (
    BLOCKED,
    DISTINCT_CONFIRMED,
    POSSIBLE_MATCH_CONFIRMED,
)
from app.features.enrollment.services.enrollment_service import _check_photos
from app.models import (
    ConfirmedDistinctPair,
    FaceEmbedding,
    FacePhotoHash,
    ManualOverrideLog,
    Student,
    University,
)
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import OTHER_MODEL_VERSION, STUB_MODEL_VERSION, StubInferencePool, photo
from tests.fake_sis import FakeSIS

JPEG = "image/jpeg"
DIMENSIONS = 512


# -- synthetic faces --------------------------------------------------------------------------


def axis(n: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[n] = 1.0
    return vector


def blend(base: Sequence[float], other_axis: int, cosine: float) -> list[float]:
    """A unit vector at exactly `cosine` to `base` (which must be orthogonal to `other_axis`)."""
    sine = math.sqrt(max(0.0, 1.0 - cosine * cosine))
    return [cosine * b + sine * o for b, o in zip(base, axis(other_axis), strict=True)]


class Face:
    """One person's three enrollment photos: a base vector and two captures at 0.95 to it.

    Each person owns six axes of the 512, so different people's photos only meet where a test
    puts them on purpose.
    """

    def __init__(
        self, name: str, slot: int, *, like: "Face | None" = None, similarity: float = 0.0
    ):
        self.name = name
        first = slot * 6
        base = blend(like.base, first, similarity) if like else axis(first)
        self.base = base
        self.vectors = [base, blend(base, first + 1, 0.95), blend(base, first + 2, 0.95)]
        self.photos = [f"vec:{name}:{n}".encode() for n in range(3)]


class VectorPool(StubInferencePool):
    """The stub pool, plus photos whose vectors a test chooses."""

    def __init__(self) -> None:
        super().__init__()
        self.vectors: dict[bytes, list[float]] = {}
        #: When set, every enrollment waits here after embedding — so two can be made to reach
        #: the duplicate check at the same moment.
        self.barrier: asyncio.Barrier | None = None

    def add(self, *faces: Face) -> None:
        for face in faces:
            self.vectors.update(zip(face.photos, face.vectors, strict=True))

    async def embed_photos(self, images: list[bytes]) -> list[PhotoFaces]:
        known = [payload in self.vectors for payload in images]
        results = await super().embed_photos(
            [b"noface" if k else p for k, p in zip(known, images, strict=True)]
        )
        if self.barrier is not None:
            await self.barrier.wait()
        return [
            PhotoFaces(
                faces=(FaceVector((10.0, 10.0, 110.0, 110.0), 0.99, tuple(self.vectors[payload])),)
            )
            if is_known
            else result
            for payload, is_known, result in zip(images, known, results, strict=True)
        ]


def files(photos: Sequence[bytes]) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("photos", (f"capture-{index}.jpg", body, JPEG)) for index, body in enumerate(photos)]


@pytest.fixture
async def enrolling(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    """An onboarded university whose API has the vector pool in place of real models."""
    async for context in build_api(make_settings(), fake_sis):
        context.app.state.inference_pool = VectorPool()
        await context.onboard()
        yield context


def pool(api: Api) -> VectorPool:
    found: VectorPool = api.app.state.inference_pool
    return found


async def student_id(api: Api, number: str) -> uuid.UUID:
    async with api.app.state.db.sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.student_number == number))
        assert student is not None
        return student.id


async def stored(api: Api, student: uuid.UUID) -> list[FaceEmbedding]:
    async with api.app.state.db.sessionmaker() as session:
        rows = await session.scalars(
            select(FaceEmbedding).where(FaceEmbedding.student_id == student)
        )
        return list(rows)


async def audit_rows(api: Api, action: str) -> list[ManualOverrideLog]:
    async with api.app.state.db.sessionmaker() as session:
        rows = await session.scalars(
            select(ManualOverrideLog).where(ManualOverrideLog.action_type == action)
        )
        return list(rows)


def form_fields(fields: dict[str, object]) -> dict[str, str | list[str]]:
    """The director's answers as multipart form fields: booleans as true/false, lists repeated."""
    data: dict[str, str | list[str]] = {}
    for key, value in fields.items():
        if isinstance(value, bool):
            data[key] = "true" if value else "false"
        elif isinstance(value, list):
            data[key] = [str(item) for item in value]
        else:
            data[key] = str(value)
    return data


async def enroll(
    api: Api, student: uuid.UUID, photos: Sequence[bytes], **answers: object
) -> httpx.Response:
    return await api.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photos),
        data=form_fields(answers),
        headers=bearer(api.sis.director_token()),
    )


async def enrolled(api: Api, number: str, face: Face) -> uuid.UUID:
    """Enroll `face` as student `number` (expected to pass)."""
    student = await student_id(api, number)
    pool(api).add(face)
    response = await enroll(api, student, face.photos)
    assert response.status_code == 201, response.text
    return student


# -- the bug ------------------------------------------------------------------------------------


async def test_the_same_photos_cannot_enroll_a_second_student(enrolling: Api) -> None:
    """The bug: student B could be enrolled with the very photos already enrolled for A."""
    alice = await student_id(enrolling, "S001")
    bob = await student_id(enrolling, "S002")
    same_photos = [photo("alice"), photo("alice", 1), photo("alice", 2)]

    first = await enroll(enrolling, alice, same_photos)
    assert first.status_code == 201, first.text

    second = await enroll(enrolling, bob, same_photos)
    assert second.status_code == 409, second.text
    assert second.json()["error"]["code"] == "duplicate_face"
    assert await stored(enrolling, bob) == []


# -- tiers ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("similarity", "status", "code", "tier"),
    [
        (0.99, 409, "duplicate_face", "same_photo"),
        (0.971, 409, "duplicate_face", "same_photo"),
        (0.969, 409, "duplicate_face", "likely_same_person"),
        (0.80, 409, "duplicate_face", "likely_same_person"),  # twins look like this
        (0.471, 409, "duplicate_face", "likely_same_person"),
        (0.469, 409, "possible_duplicate_face", "possible_match"),  # a sibling, say
        (0.391, 409, "possible_duplicate_face", "possible_match"),
        (0.389, 201, None, None),
        (0.10, 201, None, None),  # a stranger
    ],
)
async def test_each_tier_starts_exactly_at_its_threshold(
    enrolling: Api, similarity: float, status: int, code: str | None, tier: str | None
) -> None:
    alice = Face("alice", 1)
    await enrolled(enrolling, "S001", alice)
    other = Face("other", 2, like=alice, similarity=similarity)
    pool(enrolling).add(other)

    response = await enroll(enrolling, await student_id(enrolling, "S002"), other.photos)
    assert response.status_code == status, response.text
    if code is not None:
        error = response.json()["error"]
        assert error["code"] == code
        assert error["details"]["tier"] == tier


async def test_a_refusal_names_who_matched_and_what_to_do(enrolling: Api) -> None:
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    twin = Face("twin", 2, like=alice, similarity=0.80)
    pool(enrolling).add(twin)

    error = (await enroll(enrolling, await student_id(enrolling, "S002"), twin.photos)).json()[
        "error"
    ]
    details = error["details"]
    assert details["can_confirm_distinct"] is True
    assert details["can_confirm_possible_match"] is False
    assert details["hidden_matches"] == 0
    assert details["matches"] == [
        {
            "student_id": str(alice_id),
            "name": "Student 1",
            "student_number": "S001",
            "similarity": 0.8,
            "tier": "likely_same_person",
            "same_file": False,
            "photos": [0, 1, 2],
        }
    ]
    # Nothing of the other student but who they are: no vector, no image.
    assert set(details["matches"][0]) == {
        "student_id",
        "name",
        "student_number",
        "similarity",
        "tier",
        "same_file",
        "photos",
    }


async def test_the_identical_file_is_refused_with_no_way_round_it(enrolling: Api) -> None:
    alice = Face("alice", 1)
    await enrolled(enrolling, "S001", alice)
    bob = await student_id(enrolling, "S002")
    # Bob's own photos, plus one of Alice's files.
    bobs = Face("bob", 2)
    pool(enrolling).add(bobs)

    response = await enroll(
        enrolling,
        bob,
        [bobs.photos[0], bobs.photos[1], alice.photos[0]],
        confirm_possible_match=True,
        confirm_distinct_from=[await student_id(enrolling, "S001")],
        distinct_reason="twins",
    )
    # Bob's batch is inconsistent once Alice's photo is in it, which the batch check says first.
    assert response.json()["error"]["code"] == "inconsistent_photos"

    same_file = Face("alice-again", 3)
    same_file.photos = list(alice.photos)  # the same three files
    same_file.vectors = list(alice.vectors)
    pool(enrolling).add(same_file)
    response = await enroll(
        enrolling,
        bob,
        same_file.photos,
        confirm_possible_match=True,
        confirm_distinct_from=[await student_id(enrolling, "S001")],
        distinct_reason="identical twins",
    )
    assert response.status_code == 409
    details = response.json()["error"]["details"]
    assert details["tier"] == "same_photo"
    assert details["matches"][0]["same_file"] is True
    assert details["can_confirm_distinct"] is False
    assert await stored(enrolling, bob) == []


async def test_a_blocked_attempt_is_audited_without_any_vector(enrolling: Api) -> None:
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    copy = Face("copy", 2, like=alice, similarity=0.99)
    pool(enrolling).add(copy)
    bob = await student_id(enrolling, "S002")

    assert (await enroll(enrolling, bob, copy.photos)).status_code == 409

    (row,) = await audit_rows(enrolling, BLOCKED)
    assert row.performed_by == "USR-DIR"
    assert row.performed_by_role == "director"
    assert row.target_record_id == str(bob)
    assert row.details["tier"] == "same_photo"
    assert row.details["matches"] == [
        {"student_id": str(alice_id), "similarity": 0.99, "tier": "same_photo", "same_file": False}
    ]
    assert "embedding" not in str(row.details)


# -- the human decides: twins and possible matches ------------------------------------------


async def test_twins_can_be_enrolled_once_a_director_confirms_with_a_reason(enrolling: Api) -> None:
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    twin = Face("twin", 2, like=alice, similarity=0.80)
    pool(enrolling).add(twin)
    twin_id = await student_id(enrolling, "S002")

    refused = await enroll(enrolling, twin_id, twin.photos)
    assert refused.status_code == 409

    no_reason = await enroll(enrolling, twin_id, twin.photos, confirm_distinct_from=[alice_id])
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "distinct_reason_required"

    confirmed = await enroll(
        enrolling,
        twin_id,
        twin.photos,
        confirm_distinct_from=[alice_id],
        distinct_reason="Identical twins; checked against both ID cards.",
    )
    assert confirmed.status_code == 201, confirmed.text
    assert len(await stored(enrolling, twin_id)) == 3

    async with enrolling.app.state.db.sessionmaker() as session:
        (pair,) = (await session.scalars(select(ConfirmedDistinctPair))).all()
    assert (pair.student_a_id, pair.student_b_id) == tuple(sorted([alice_id, twin_id]))
    assert pair.confirmed_by == "USR-DIR"
    assert pair.reason == "Identical twins; checked against both ID cards."
    assert pair.similarity == pytest.approx(0.80, abs=1e-4)

    (override,) = await audit_rows(enrolling, DISTINCT_CONFIRMED)
    assert override.reason == "Identical twins; checked against both ID cards."
    assert override.details["matches"][0]["student_id"] == str(alice_id)


async def test_a_confirmed_pair_is_not_asked_about_again(enrolling: Api) -> None:
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    twin = Face("twin", 2, like=alice, similarity=0.80)
    pool(enrolling).add(twin)
    twin_id = await student_id(enrolling, "S002")
    first = await enroll(
        enrolling, twin_id, twin.photos, confirm_distinct_from=[alice_id], distinct_reason="twins"
    )
    assert first.status_code == 201

    # Re-enrolling either twin with new photos goes straight through...
    again = Face("twin-again", 3, like=alice, similarity=0.82)
    pool(enrolling).add(again)
    assert (await enroll(enrolling, twin_id, again.photos)).status_code == 201
    alice_again = Face("alice-again", 4, like=twin, similarity=0.85)
    pool(enrolling).add(alice_again)
    assert (await enroll(enrolling, alice_id, alice_again.photos)).status_code == 201

    # ...but the very same photograph is still refused.
    shared = await enroll(enrolling, twin_id, alice_again.photos)
    assert shared.status_code == 409
    assert shared.json()["error"]["details"]["tier"] == "same_photo"


async def test_a_confirmation_must_cover_every_likely_match(enrolling: Api) -> None:
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    sister = Face("sister", 2, like=alice, similarity=0.75)
    await enrolled_after_confirming(enrolling, "S002", sister, alice_id)
    triplet = Face("triplet", 3, like=alice, similarity=0.78)
    pool(enrolling).add(triplet)

    only_one = await enroll(
        enrolling,
        await student_id(enrolling, "S003"),
        triplet.photos,
        confirm_distinct_from=[alice_id],
        distinct_reason="triplets",
    )
    assert only_one.status_code == 409
    named = {m["student_number"] for m in only_one.json()["error"]["details"]["matches"]}
    assert named == {"S001", "S002"}


async def enrolled_after_confirming(
    api: Api, number: str, face: Face, distinct_from: uuid.UUID
) -> uuid.UUID:
    student = await student_id(api, number)
    pool(api).add(face)
    response = await enroll(
        api, student, face.photos, confirm_distinct_from=[distinct_from], distinct_reason="twins"
    )
    assert response.status_code == 201, response.text
    return student


async def test_a_possible_match_goes_through_once_confirmed(enrolling: Api) -> None:
    alice = Face("alice", 1)
    await enrolled(enrolling, "S001", alice)
    sibling = Face("sibling", 2, like=alice, similarity=0.42)
    pool(enrolling).add(sibling)
    sibling_id = await student_id(enrolling, "S002")

    asked = await enroll(enrolling, sibling_id, sibling.photos)
    assert asked.status_code == 409
    assert asked.json()["error"]["details"]["can_confirm_possible_match"] is True
    assert await audit_rows(enrolling, BLOCKED) == []  # a question, not a refusal

    confirmed = await enroll(enrolling, sibling_id, sibling.photos, confirm_possible_match=True)
    assert confirmed.status_code == 201, confirmed.text
    (row,) = await audit_rows(enrolling, POSSIBLE_MATCH_CONFIRMED)
    assert row.details["matches"][0]["similarity"] == pytest.approx(0.42, abs=1e-4)


async def test_confirming_a_possible_match_does_not_unlock_a_likely_one(enrolling: Api) -> None:
    alice = Face("alice", 1)
    await enrolled(enrolling, "S001", alice)
    twin = Face("twin", 2, like=alice, similarity=0.80)
    pool(enrolling).add(twin)
    response = await enroll(
        enrolling, await student_id(enrolling, "S002"), twin.photos, confirm_possible_match=True
    )
    assert response.status_code == 409
    assert response.json()["error"]["details"]["tier"] == "likely_same_person"


# -- never flagged ----------------------------------------------------------------------------


async def test_re_enrolling_yourself_is_never_a_duplicate(enrolling: Api) -> None:
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    # The very same files again, then new photos of the same person: both replace the set.
    assert (await enroll(enrolling, alice_id, alice.photos)).status_code == 201
    newer = Face("alice-newer", 2, like=alice, similarity=0.85)
    pool(enrolling).add(newer)
    assert (await enroll(enrolling, alice_id, newer.photos)).status_code == 201
    assert len(await stored(enrolling, alice_id)) == 3
    async with enrolling.app.state.db.sessionmaker() as session:
        hashes = (await session.scalars(select(FacePhotoHash))).all()
    assert {h.student_id for h in hashes} == {alice_id}
    assert len(hashes) == 3


async def test_deleting_an_enrollment_frees_its_photos(enrolling: Api) -> None:
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    deleted = await enrolling.client.delete(
        f"/api/students/{alice_id}/face-enrollment", headers=bearer(enrolling.sis.director_token())
    )
    assert deleted.status_code == 204
    # With Alice's face gone, the same photos may now stand for the right student.
    assert (
        await enroll(enrolling, await student_id(enrolling, "S002"), alice.photos)
    ).status_code == 201


async def other_university_student(
    api: Api, face: Face, *, version: str = STUB_MODEL_VERSION
) -> None:
    """A student of a second university, enrolled (directly) with `face` and its files."""
    async with api.app.state.db.sessionmaker() as session:
        university = University(sis_university_id="U-OTHER", timezone="Asia/Beirut")
        session.add(university)
        await session.flush()
        student = Student(
            university_id=university.id,
            sis_student_id="X1",
            sis_user_id="USR-X1",
            name="Elsewhere",
            student_number="X001",
            email="x1@elsewhere.example",
            status=StudentStatus.ACTIVE,
            synced_at=datetime.now(UTC),
        )
        session.add(student)
        await session.flush()
        session.add_all(
            FaceEmbedding(student_id=student.id, embedding=v, model_version=version)
            for v in face.vectors
        )
        from app.features.enrollment.services.duplicate_service import photo_sha256

        session.add_all(
            FacePhotoHash(
                university_id=university.id, student_id=student.id, sha256=photo_sha256(p)
            )
            for p in face.photos
        )
        await session.commit()


async def test_the_same_face_in_another_university_is_not_a_duplicate(enrolling: Api) -> None:
    alice = Face("alice", 1)
    await other_university_student(enrolling, alice)
    pool(enrolling).add(alice)
    response = await enroll(enrolling, await student_id(enrolling, "S001"), alice.photos)
    assert response.status_code == 201, response.text


async def test_vectors_of_another_model_are_not_compared(enrolling: Api) -> None:
    alice = Face("alice", 1)
    stale = await student_id(enrolling, "S001")
    async with enrolling.app.state.db.sessionmaker() as session:
        session.add_all(
            FaceEmbedding(student_id=stale, embedding=v, model_version=OTHER_MODEL_VERSION)
            for v in alice.vectors
        )
        await session.commit()
    retaken = Face("alice-retaken", 2, like=alice, similarity=0.99)  # other files, same face
    pool(enrolling).add(retaken)
    response = await enroll(enrolling, await student_id(enrolling, "S002"), retaken.photos)
    assert response.status_code == 201, response.text


async def test_an_inactive_student_still_counts(enrolling: Api) -> None:
    """A person re-admitted under a new record is still one face."""
    alice = Face("alice", 1)
    alice_id = await enrolled(enrolling, "S001", alice)
    async with enrolling.app.state.db.sessionmaker() as session:
        student = await session.get(Student, alice_id)
        assert student is not None
        student.status = StudentStatus.INACTIVE
        await session.commit()
    copy = Face("copy", 2, like=alice, similarity=0.9)
    pool(enrolling).add(copy)
    response = await enroll(enrolling, await student_id(enrolling, "S002"), copy.photos)
    assert response.status_code == 409


# -- one batch --------------------------------------------------------------------------------


async def test_a_batch_showing_two_people_is_refused_before_any_comparison(enrolling: Api) -> None:
    alice, bob = Face("alice", 1), Face("bob", 2)
    pool(enrolling).add(alice, bob)
    response = await enroll(
        enrolling,
        await student_id(enrolling, "S001"),
        [alice.photos[0], alice.photos[1], bob.photos[0]],
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "inconsistent_photos"


def test_the_quality_gate_still_speaks_first() -> None:
    """A poor photo is refused as before; the duplicate check never sees it."""
    face = FaceVector((0.0, 0.0, 100.0, 100.0), 0.99, (1.0, 0.0))
    problems = _check_photos([PhotoFaces(faces=(face,), quality_reasons=("too_dark",))])
    assert [p.code for p in problems] == ["poor_quality"]


# -- two directors at once ----------------------------------------------------------------------


async def test_two_enrollments_of_one_face_at_once_cannot_both_pass(enrolling: Api) -> None:
    """Different files of the same face, so only the lock — not the file fingerprint — can stop
    the second: both requests reach the check at the same moment."""
    alice = Face("alice", 1)
    copy = Face("copy", 2, like=alice, similarity=0.99)
    stub = pool(enrolling)
    stub.add(alice, copy)
    stub.barrier = asyncio.Barrier(2)
    first, second = await asyncio.gather(
        enroll(enrolling, await student_id(enrolling, "S001"), alice.photos),
        enroll(enrolling, await student_id(enrolling, "S002"), copy.photos),
    )
    assert sorted([first.status_code, second.status_code]) == [201, 409]


async def test_the_photo_fingerprint_is_unique_per_university(enrolling: Api) -> None:
    """The last safety net behind the lock."""
    one, two = await student_id(enrolling, "S001"), await student_id(enrolling, "S002")
    async with enrolling.app.state.db.sessionmaker() as session:
        university = (await session.get(Student, one)).university_id  # type: ignore[union-attr]
        session.add(FacePhotoHash(university_id=university, student_id=one, sha256="a" * 64))
        await session.flush()
        session.add(FacePhotoHash(university_id=university, student_id=two, sha256="a" * 64))
        with pytest.raises(IntegrityError):
            await session.flush()


async def test_a_pair_is_stored_once_in_canonical_order(enrolling: Api) -> None:
    one, two = await student_id(enrolling, "S001"), await student_id(enrolling, "S002")
    low, high = sorted([one, two])
    async with enrolling.app.state.db.sessionmaker() as session:
        university = (await session.get(Student, one)).university_id  # type: ignore[union-attr]

        def pair(a: uuid.UUID, b: uuid.UUID) -> ConfirmedDistinctPair:
            return ConfirmedDistinctPair(
                university_id=university,
                student_a_id=a,
                student_b_id=b,
                confirmed_by="USR-DIR",
                reason="twins",
                similarity=0.8,
            )

        session.add(pair(high, low))
        with pytest.raises(IntegrityError):  # the reverse order breaks the CHECK
            await session.flush()
        await session.rollback()
        session.add(pair(low, high))
        await session.flush()
        session.add(pair(low, high))
        with pytest.raises(IntegrityError):  # and a pair is stored once
            await session.flush()


# -- the only write path --------------------------------------------------------------------------


async def test_the_sis_sync_never_writes_faces(enrolling: Api) -> None:
    """The SIS has no photos and the sync writes no embedding or fingerprint (Step 0: the
    enrollment endpoint is the only path that writes either)."""
    response = await enrolling.client.post(
        "/api/sync", headers=bearer(enrolling.sis.director_token())
    )
    assert response.status_code in (200, 202), response.text
    async with enrolling.app.state.db.sessionmaker() as session:
        assert (await session.scalars(select(FaceEmbedding))).all() == []
        assert (await session.scalars(select(FacePhotoHash))).all() == []
