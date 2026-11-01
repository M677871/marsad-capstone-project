"""Finding a student on the enrollment screen (`GET /students?q=...`), and who may be named.

Real `mrsad_test` database. The university is the fake SIS's U1 (Student 1-4, S001-S004, in
CSIS222 sections A and B and CS401 section A), plus a few students added here with the awkward
names a search box meets: a first and last name, numbers sharing a prefix, a literal % and _.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.core.auth import SISClaims
from app.core.enums import Role, StudentStatus
from app.core.identity.services.access import can_view_student
from app.core.identity.services.principal import Principal
from app.core.reference.models.academic import CourseSection
from app.models import FaceEmbedding, Instructor, Student, University
from tests.conftest import Api, bearer, build_api, make_settings
from tests.fake_inference import OTHER_MODEL_VERSION, StubInferencePool, photo
from tests.fake_sis import FakeSIS

EXTRA = [
    # (name, student number, SIS id, email, phone)
    ("John Doe", "2310042", "SIS-JD", "john.doe@u1.example", "+96171123456"),
    ("Joanna Smith", "2310099", "SIS-JS", "joanna@u1.example", None),
    ("Rami 100% Sure", "2410001", "SIS-RS", "rami@u1.example", None),
    ("Lina_Under", "2410002", "SIS-LU", "lina@u1.example", None),
]


@pytest.fixture
async def searching(fake_sis: FakeSIS) -> AsyncIterator[Api]:
    async for context in build_api(make_settings(), fake_sis):
        context.app.state.inference_pool = StubInferencePool()
        university_id = await context.onboard()
        async with context.app.state.db.sessionmaker() as session:
            session.add_all(
                Student(
                    university_id=university_id,
                    sis_student_id=sis_id,
                    sis_user_id=f"USR-{sis_id}",
                    name=name,
                    student_number=number,
                    email=email,
                    phone=phone,
                    status=StudentStatus.ACTIVE,
                    synced_at=datetime.now(UTC),
                )
                for name, number, sis_id, email, phone in EXTRA
            )
            await session.commit()
        yield context


async def search(api: Api, token: str | None = None, **params: object) -> dict:  # type: ignore[type-arg]
    response = await api.client.get(
        "/api/students",
        params={k: str(v) for k, v in params.items()},
        headers=bearer(token or api.sis.director_token()),
    )
    assert response.status_code == 200, response.text
    body: dict = response.json()  # type: ignore[type-arg]
    return body


def names(body: dict) -> list[str]:  # type: ignore[type-arg]
    return [row["student"]["name"] for row in body["students"]]


async def local_id(api: Api, number: str) -> uuid.UUID:
    async with api.app.state.db.sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.student_number == number))
        assert student is not None
        return student.id


# -- with no search: unchanged ------------------------------------------------------------------

ALL_BY_NAME = [
    "Joanna Smith",
    "John Doe",
    "Lina_Under",
    "Rami 100% Sure",
    "Student 1",
    "Student 2",
    "Student 3",
    "Student 4",
]


async def test_without_a_search_every_active_student_is_listed_by_name(searching: Api) -> None:
    body = await search(searching)
    assert names(body) == ALL_BY_NAME
    assert body["total"] == len(ALL_BY_NAME)
    assert set(body) == {"students", "current_model_version", "stale_students", "total"}
    assert set(body["students"][0]["student"]) == {
        "id",
        "sis_student_id",
        "name",
        "student_number",
        "email",
    }


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
async def test_an_empty_search_is_no_search(searching: Api, blank: str) -> None:
    assert names(await search(searching, q=blank)) == ALL_BY_NAME


# -- what a word matches --------------------------------------------------------------------------


@pytest.mark.parametrize("q", ["john", "JOHN", "Doe", "ohn D", "doe john", "john doe"])
async def test_a_name_matches_in_part_in_any_case_and_any_order(searching: Api, q: str) -> None:
    assert names(await search(searching, q=q)) == ["John Doe"]


async def test_every_word_must_match_something(searching: Api) -> None:
    assert names(await search(searching, q="2310")) == ["Joanna Smith", "John Doe"]
    assert names(await search(searching, q="john 2310")) == ["John Doe"]
    assert names(await search(searching, q="john 2410")) == []


@pytest.mark.parametrize(
    ("q", "found"),
    [
        ("S003", ["Student 3"]),  # student number
        ("sis-js", ["Joanna Smith"]),  # SIS id
        ("john.doe@", ["John Doe"]),  # email
        ("71123", ["John Doe"]),  # phone
        ("cs401", ["Student 1", "Student 3"]),  # a course they are enrolled in
    ],
)
async def test_other_identifying_fields_match_too(searching: Api, q: str, found: list[str]) -> None:
    assert names(await search(searching, q=q)) == found


@pytest.mark.parametrize(("q", "found"), [("%", ["Rami 100% Sure"]), ("_", ["Lina_Under"])])
async def test_typed_wildcards_are_plain_text(searching: Api, q: str, found: list[str]) -> None:
    assert names(await search(searching, q=q)) == found


async def test_a_backslash_is_plain_text_too(searching: Api) -> None:
    assert names(await search(searching, q="\\")) == []


async def test_nothing_found_is_an_empty_page(searching: Api) -> None:
    body = await search(searching, q="nobody-has-this")
    assert (body["students"], body["total"]) == ([], 0)


async def test_an_overlong_search_is_refused(searching: Api) -> None:
    response = await searching.client.get(
        "/api/students", params={"q": "x" * 101}, headers=bearer(searching.sis.director_token())
    )
    assert response.status_code == 422


# -- pages and filters ----------------------------------------------------------------------------


async def test_pages_are_stable_and_counted(searching: Api) -> None:
    pages = [names(await search(searching, limit=3, offset=o)) for o in (0, 3, 6)]
    assert [n for page in pages for n in page] == ALL_BY_NAME
    assert (await search(searching, limit=3, offset=3))["total"] == len(ALL_BY_NAME)
    assert names(await search(searching, q="student", limit=2, offset=2)) == [
        "Student 3",
        "Student 4",
    ]


async def test_a_page_has_a_size_limit(searching: Api) -> None:
    response = await searching.client.get(
        "/api/students", params={"limit": "201"}, headers=bearer(searching.sis.director_token())
    )
    assert response.status_code == 422


async def test_the_enrollment_filter_combines_with_the_search(searching: Api) -> None:
    enrolled = await local_id(searching, "S001")
    response = await searching.client.post(
        f"/api/students/{enrolled}/face-enrollment",
        files=[("photos", (f"c{i}.jpg", photo("alice", i), "image/jpeg")) for i in range(3)],
        headers=bearer(searching.sis.director_token()),
    )
    assert response.status_code == 201, response.text
    stale = await local_id(searching, "S002")
    async with searching.app.state.db.sessionmaker() as session:
        session.add(
            FaceEmbedding(
                student_id=stale, embedding=[1.0] + [0.0] * 511, model_version=OTHER_MODEL_VERSION
            )
        )
        await session.commit()

    assert names(await search(searching, enrollment="enrolled")) == ["Student 1"]
    assert names(await search(searching, enrollment="needs_review")) == ["Student 2"]
    not_enrolled = await search(searching, enrollment="not_enrolled", q="student")
    assert names(not_enrolled) == ["Student 3", "Student 4"]
    assert not_enrolled["total"] == 2


async def test_the_section_filter(searching: Api) -> None:
    async with searching.app.state.db.sessionmaker() as session:
        section_b = await session.scalar(
            select(CourseSection.id).where(CourseSection.sis_section_id == "S2")
        )
    assert names(await search(searching, section_id=section_b)) == ["Student 3", "Student 4"]
    # ("4" alone would also find Student 3, through the course code CS401.)
    assert names(await search(searching, section_id=section_b, q="st4@")) == ["Student 4"]


# -- who can find whom ----------------------------------------------------------------------------


async def test_another_universitys_students_are_never_found(searching: Api) -> None:
    async with searching.app.state.db.sessionmaker() as session:
        other = University(sis_university_id="U-OTHER", timezone="Asia/Beirut")
        session.add(other)
        await session.flush()
        session.add(
            Student(
                university_id=other.id,
                sis_student_id="X1",
                sis_user_id="USR-X1",
                name="John Elsewhere",
                student_number="2310777",
                email="john@elsewhere.example",
                status=StudentStatus.ACTIVE,
                synced_at=datetime.now(UTC),
            )
        )
        await session.commit()
    assert names(await search(searching, q="john")) == ["John Doe"]
    assert "John Elsewhere" not in names(await search(searching))


async def test_an_inactive_student_is_not_listed(searching: Api) -> None:
    async with searching.app.state.db.sessionmaker() as session:
        john = await session.scalar(select(Student).where(Student.name == "John Doe"))
        assert john is not None
        john.status = StudentStatus.INACTIVE
        await session.commit()
    assert names(await search(searching, q="john")) == []


@pytest.mark.parametrize("role", ["instructor", "student"])
async def test_only_a_director_can_search(searching: Api, role: str) -> None:
    token = (
        searching.sis.instructor_token() if role == "instructor" else searching.sis.student_token()
    )
    response = await searching.client.get(
        "/api/students", params={"q": "john"}, headers=bearer(token)
    )
    assert response.status_code == 403


# -- may this user be told about that student? ---------------------------------------------


async def principal(api: Api, role: Role, *, who: str | None = None) -> Principal:
    async with api.app.state.db.sessionmaker() as session:
        university = await session.scalar(
            select(University).where(University.sis_university_id == "U1")
        )
        assert university is not None
        instructor = (
            await session.scalar(select(Instructor).where(Instructor.sis_instructor_id == who))
            if role is Role.INSTRUCTOR
            else None
        )
        student = (
            await session.scalar(select(Student).where(Student.sis_student_id == who))
            if role is Role.STUDENT
            else None
        )
    claims = SISClaims(user_id="USR-X", role=role, university_id="U1", expires_at=datetime.now(UTC))
    return Principal(
        token="t", claims=claims, university=university, instructor=instructor, student=student
    )


async def test_visibility_follows_the_existing_rules(searching: Api) -> None:
    ids = {n: await local_id(searching, n) for n in ("S001", "S002", "S003", "S004")}
    director = await principal(searching, Role.DIRECTOR)
    teaches_cs401 = await principal(searching, Role.INSTRUCTOR, who="I2")  # S3: ST1, ST3
    student_two = await principal(searching, Role.STUDENT, who="ST2")
    async with searching.app.state.db.sessionmaker() as session:
        assert all([await can_view_student(session, director, i) for i in ids.values()])
        assert [await can_view_student(session, teaches_cs401, ids[n]) for n in ids] == [
            True,
            False,
            True,
            False,
        ]
        assert [await can_view_student(session, student_two, ids[n]) for n in ids] == [
            False,
            True,
            False,
            False,
        ]
        assert not await can_view_student(session, director, uuid.uuid4())
