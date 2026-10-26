"""Biometric enrollment endpoints (spec §4.3, plan §9.1).

Run against the real `mrsad_test` pgvector database — the embeddings really are written, really
are searched with cosine distance, and really are filtered by `model_version`. Only the model
itself is a double (`fake_inference.py`), so that "two faces in one photo" and "a batch that
mixes two people" can be produced on demand.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import FaceEmbedding, Student
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import (
    OTHER_MODEL_VERSION,
    STUB_MODEL_VERSION,
    StubInferencePool,
    photo,
    vector_for,
)
from tests.fake_sis import FakeSIS

JPEG = "image/jpeg"


def files(*photos: bytes, field: str = "photos") -> list[tuple[str, tuple[str, bytes, str]]]:
    return [(field, (f"capture-{index}.jpg", body, JPEG)) for index, body in enumerate(photos)]


@pytest.fixture
async def enrolling(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    """An onboarded university whose API has the stub pool in place of real models."""
    async for context in build_api(make_settings(), fake_sis):
        context.app.state.inference_pool = StubInferencePool()
        await context.onboard()
        yield context


async def student_id(api: Api, number: str = "S001") -> uuid.UUID:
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


# -- the happy path --------------------------------------------------------------------------


async def test_three_photos_of_one_student_are_enrolled(enrolling: Api) -> None:
    student = await student_id(enrolling)
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["photos_accepted"] == 3
    assert body["model_version"] == STUB_MODEL_VERSION
    assert body["consistency"] > 0.9

    rows = await stored(enrolling, student)
    assert len(rows) == 3
    assert {row.model_version for row in rows} == {STUB_MODEL_VERSION}
    assert all(len(row.embedding) == 512 for row in rows)


async def test_re_enrolling_replaces_the_previous_photos(enrolling: Api) -> None:
    """A student has one face: a second enrollment is a correction, not an addition."""
    student = await student_id(enrolling)
    for identity in ("alice", "bob"):
        response = await enrolling.client.post(
            f"/api/students/{student}/face-enrollment",
            files=files(photo(identity), photo(identity, 1), photo(identity, 2)),
            headers=bearer(enrolling.sis.director_token()),
        )
        assert response.status_code == 201, response.text

    rows = await stored(enrolling, student)
    assert len(rows) == 3
    # The stored vectors are bob's, not a mix of both.
    assert sum(a * b for a, b in zip(rows[0].embedding, vector_for("bob"), strict=True)) > 0.9


async def test_a_failed_re_enrollment_leaves_the_existing_one_intact(enrolling: Api) -> None:
    """Refusing a batch must not also destroy what the student already had."""
    student = await student_id(enrolling)
    first = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert first.status_code == 201
    before = {row.id for row in await stored(enrolling, student)}

    spoiled = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("bob"), photo("bob", 1), photo("carol")),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert spoiled.status_code == 422
    assert {row.id for row in await stored(enrolling, student)} == before


async def test_the_photo_bytes_are_never_persisted(enrolling: Api) -> None:
    """Spec §4.3: the image is discarded. Nothing in the schema can hold one."""
    student = await student_id(enrolling)
    await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    async with enrolling.app.state.db.sessionmaker() as session:
        rows = list(await session.scalars(select(FaceEmbedding)))
    columns = {column.name for column in FaceEmbedding.__table__.columns}
    assert columns == {"id", "created_at", "student_id", "embedding", "model_version"}
    assert all(not isinstance(row.embedding, bytes | str) for row in rows)


# -- refusals --------------------------------------------------------------------------------


@pytest.mark.parametrize("count", [2, 6])
async def test_too_few_or_too_many_photos_are_refused(enrolling: Api, count: int) -> None:
    student = await student_id(enrolling)
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(*[photo("alice", n) for n in range(count)]),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "wrong_photo_count"
    assert await stored(enrolling, student) == []


async def test_a_photo_with_no_face_names_the_photo_that_failed(enrolling: Api) -> None:
    student = await student_id(enrolling)
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), b"noface", photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "photos_rejected"
    assert error["details"]["photos"] == [
        {"index": 1, "code": "no_face_detected", "message": "No face was detected in this photo"}
    ]
    assert await stored(enrolling, student) == []


async def test_a_photo_with_two_people_is_refused(enrolling: Api) -> None:
    """Enrollment needs exactly one face, or the wrong person could be enrolled."""
    student = await student_id(enrolling)
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), b"twofaces"),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 422
    problems = response.json()["error"]["details"]["photos"]
    assert problems[0]["index"] == 2
    assert problems[0]["code"] == "multiple_faces"


async def test_a_batch_that_mixes_two_people_is_refused_entirely(enrolling: Api) -> None:
    """The consistency check (plan §9.1). A partial save would attach the wrong face for good."""
    student = await student_id(enrolling)
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("bob")),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "inconsistent_photos"
    assert await stored(enrolling, student) == []


async def test_an_unreadable_file_is_reported_not_crashed_on(enrolling: Api) -> None:
    student = await student_id(enrolling)
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(b"broken", photo("alice", 1), photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["photos"][0]["code"] == "unreadable_photo"


async def test_a_non_image_upload_is_refused_before_any_inference(enrolling: Api) -> None:
    student = await student_id(enrolling)
    pool: StubInferencePool = enrolling.app.state.inference_pool
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=[
            ("photos", ("payload.pdf", b"%PDF-1.7", "application/pdf")),
            *files(photo("a"), photo("a", 1)),
        ],
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["photos"][0]["code"] == "unsupported_type"
    assert pool.calls == []  # never reached the model


async def test_an_oversized_photo_is_refused(enrolling: Api) -> None:
    student = await student_id(enrolling)
    enrolling.app.state.settings.enroll_max_photo_bytes = 1024
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), b"x" * 2048),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["photos"][0]["code"] == "photo_too_large"


# -- who is allowed ---------------------------------------------------------------------------


@pytest.mark.parametrize("token_for", ["instructor", "student"])
async def test_only_a_director_can_enroll(enrolling: Api, token_for: str) -> None:
    student = await student_id(enrolling)
    token = (
        enrolling.sis.instructor_token()
        if token_for == "instructor"
        else enrolling.sis.student_token()
    )
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(token),
    )
    assert response.status_code == 403
    assert await stored(enrolling, student) == []


async def test_a_platform_admin_token_is_refused(enrolling: Api) -> None:
    student = await student_id(enrolling)
    response = await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(await enrolling.admin_token()),
    )
    assert response.status_code == 401


async def test_a_student_from_another_university_is_not_found(enrolling: Api) -> None:
    response = await enrolling.client.post(
        f"/api/students/{uuid.uuid4()}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "student_not_found"


# -- the model being unavailable ---------------------------------------------------------------


async def test_a_missing_checkpoint_gives_503_with_the_reason(fake_sis: FakeSIS) -> None:
    """A fresh clone has no checkpoint. That must say so, not fail as if the photos were bad."""
    async for context in build_api(make_settings(), fake_sis):
        context.app.state.inference_pool = StubInferencePool(
            unavailable="face recognition checkpoint not found at /nowhere.pth"
        )
        await context.onboard()
        student = await student_id(context)
        response = await context.client.post(
            f"/api/students/{student}/face-enrollment",
            files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
            headers=bearer(context.sis.director_token()),
        )
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "model_unavailable"
        assert "checkpoint not found" in response.json()["error"]["message"]

        health = await context.client.get("/api/health")
        assert health.json()["checks"]["face_recognition"] == "unavailable"


# -- listing and deleting ----------------------------------------------------------------------


async def test_the_student_list_shows_who_is_enrolled(enrolling: Api) -> None:
    student = await student_id(enrolling)
    await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    response = await enrolling.client.get(
        "/api/students", headers=bearer(enrolling.sis.director_token())
    )
    assert response.status_code == 200
    body = response.json()
    assert body["current_model_version"] == STUB_MODEL_VERSION
    rows = {row["student"]["student_number"]: row for row in body["students"]}
    assert rows["S001"]["photo_count"] == 3
    assert rows["S001"]["matches_current_model"] is True
    assert rows["S002"]["photo_count"] == 0


async def test_embeddings_from_another_model_are_flagged_for_re_enrollment(
    enrolling: Api,
) -> None:
    """A checkpoint change invalidates stored vectors; the UI must not pretend otherwise."""
    student = await student_id(enrolling)
    async with enrolling.app.state.db.sessionmaker() as session:
        session.add(
            FaceEmbedding(
                student_id=student,
                embedding=vector_for("alice"),
                model_version=OTHER_MODEL_VERSION,
            )
        )
        await session.commit()

    response = await enrolling.client.get(
        "/api/students", headers=bearer(enrolling.sis.director_token())
    )
    body = response.json()
    row = next(r for r in body["students"] if r["student"]["student_number"] == "S001")
    assert row["photo_count"] == 1
    assert row["matches_current_model"] is False
    # And the director is told at the top of the page, not left to spot it per student.
    assert body["stale_students"] == 1


async def test_a_student_on_the_old_model_is_not_recognised_at_all(enrolling: Api) -> None:
    """The safety property behind the re-enrollment rule: stale embeddings never match.

    A checkpoint change does not produce wrong matches — it produces no matches.
    """
    student = await student_id(enrolling)
    async with enrolling.app.state.db.sessionmaker() as session:
        session.add_all(
            FaceEmbedding(
                student_id=student,
                embedding=vector_for("alice", variant=n),
                model_version=OTHER_MODEL_VERSION,
            )
            for n in range(3)
        )
        await session.commit()

    checked = await verify(enrolling, student, photo("alice", 9))
    body = checked.json()
    assert body["outcome"] == "reject"
    assert body["is_expected_student"] is False
    assert body["best"] is None

    # Re-enrolling is what fixes it.
    await enroll(enrolling, student, "alice")
    listing = await enrolling.client.get(
        "/api/students", headers=bearer(enrolling.sis.director_token())
    )
    assert listing.json()["stale_students"] == 0
    assert (await verify(enrolling, student, photo("alice", 9))).json()["outcome"] == "accept"


async def test_deleting_an_enrollment_removes_the_biometric_data(enrolling: Api) -> None:
    student = await student_id(enrolling)
    await enrolling.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo("alice"), photo("alice", 1), photo("alice", 2)),
        headers=bearer(enrolling.sis.director_token()),
    )
    response = await enrolling.client.delete(
        f"/api/students/{student}/face-enrollment",
        headers=bearer(enrolling.sis.director_token()),
    )
    assert response.status_code == 204
    assert await stored(enrolling, student) == []

    again = await enrolling.client.delete(
        f"/api/students/{student}/face-enrollment",
        headers=bearer(enrolling.sis.director_token()),
    )
    assert again.status_code == 404


# -- verification ------------------------------------------------------------------------------


async def enroll(api: Api, student: uuid.UUID, identity: str) -> None:
    response = await api.client.post(
        f"/api/students/{student}/face-enrollment",
        files=files(photo(identity), photo(identity, 1), photo(identity, 2)),
        headers=bearer(api.sis.director_token()),
    )
    assert response.status_code == 201, response.text


async def verify(api: Api, student: uuid.UUID, payload: bytes) -> AsyncClient:
    return await api.client.post(
        f"/api/students/{student}/face-enrollment/verify",
        files=files(payload, field="photo"),
        headers=bearer(api.sis.director_token()),
    )


async def test_a_second_capture_of_the_same_person_matches(enrolling: Api) -> None:
    """The Phase 5 exit criterion, at the API level."""
    student = await student_id(enrolling)
    await enroll(enrolling, student, "alice")

    response = await verify(enrolling, student, photo("alice", 9))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["outcome"] == "accept"
    assert body["is_expected_student"] is True
    assert body["best"]["student_id"] == str(student)
    assert body["best"]["similarity"] > 0.9


async def test_a_capture_of_a_different_person_does_not_match(enrolling: Api) -> None:
    student = await student_id(enrolling)
    await enroll(enrolling, student, "alice")

    body = (await verify(enrolling, student, photo("carol"))).json()
    assert body["outcome"] == "reject"
    assert body["is_expected_student"] is False


async def test_verification_searches_every_enrolled_student_not_just_this_one(
    enrolling: Api,
) -> None:
    """Checking only the expected student would confirm an enrollment that is actually wrong."""
    alice_row = await student_id(enrolling, "S001")
    bob_row = await student_id(enrolling, "S002")
    await enroll(enrolling, alice_row, "alice")
    await enroll(enrolling, bob_row, "bob")

    # A capture of bob, checked against alice's record.
    body = (await verify(enrolling, alice_row, photo("bob", 7))).json()
    assert body["is_expected_student"] is False
    assert body["best"]["student_id"] == str(bob_row)
    assert body["best"]["name"] == "Student 2"


async def test_verification_ignores_embeddings_from_another_model(enrolling: Api) -> None:
    """Comparing across embedding spaces produces confident nonsense, so it never happens."""
    student = await student_id(enrolling)
    async with enrolling.app.state.db.sessionmaker() as session:
        session.add(
            FaceEmbedding(
                student_id=student,
                embedding=vector_for("alice"),
                model_version=OTHER_MODEL_VERSION,
            )
        )
        await session.commit()

    body = (await verify(enrolling, student, photo("alice"))).json()
    assert body["outcome"] == "reject"
    assert body["best"] is None


async def test_a_verification_capture_needs_exactly_one_face(enrolling: Api) -> None:
    student = await student_id(enrolling)
    await enroll(enrolling, student, "alice")
    assert (await verify(enrolling, student, b"noface")).status_code == 422
    two = await verify(enrolling, student, b"twofaces")
    assert two.json()["error"]["code"] == "multiple_faces"
