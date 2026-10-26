"""Sync from the SIS: complete, idempotent, reflects changes, and never leaves partial data."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import EnrollmentStatus, StudentStatus, SyncStatus
from app.models import (
    Course,
    CourseSection,
    Instructor,
    InstructorAssignment,
    SectionEnrollment,
    SectionSchedule,
    Semester,
    Student,
    University,
)
from tests.conftest import Api

Sessions = async_sessionmaker[AsyncSession]


async def count(session: AsyncSession, model: type) -> int:
    return int(await session.scalar(select(func.count()).select_from(model)) or 0)


async def enrollment_status(
    session: AsyncSession, sis_section_id: str, sis_student_id: str
) -> SectionEnrollment | None:
    enrollment: SectionEnrollment | None = await session.scalar(
        select(SectionEnrollment)
        .join(CourseSection, SectionEnrollment.section_id == CourseSection.id)
        .join(Student, SectionEnrollment.student_id == Student.id)
        .where(
            CourseSection.sis_section_id == sis_section_id,
            Student.sis_student_id == sis_student_id,
        )
    )
    return enrollment


async def test_initial_sync_copies_everything(api: Api, sessionmaker: Sessions) -> None:
    university_id = await api.onboard(sync=False)
    result = await api.app.state.sync_service.sync(university_id)

    assert result.status is SyncStatus.OK
    created = {name: counts.created for name, counts in result.counts.items()}
    assert created == {
        "semesters": 1,
        "students": 4,
        "instructors": 2,
        "courses": 2,
        "sections": 3,
        "schedules": 4,
        "instructor_assignments": 3,
        "enrollments": 6,
    }
    async with sessionmaker() as session:
        university = await session.get(University, university_id)
        assert university is not None
        assert university.name == "Fake University"
        assert university.last_sync_status is SyncStatus.OK
        assert university.last_synced_at is not None
        section = await session.scalar(
            select(CourseSection).where(CourseSection.sis_section_id == "S3")
        )
        assert section is not None
        slots = (
            await session.scalars(
                select(SectionSchedule)
                .where(SectionSchedule.section_id == section.id)
                .order_by(SectionSchedule.sis_schedule_id)
            )
        ).all()
        assert [(s.day_of_week.value, s.start_time.isoformat()) for s in slots] == [
            ("Tuesday", "11:00:00"),
            ("Thursday", "11:00:00"),
        ]
        instructor = await session.scalar(
            select(Instructor).where(Instructor.sis_instructor_id == "I1")
        )
        assert instructor is not None
        assert instructor.phone == "+96170000001"
        assert section.instructor_id is not None


async def test_resync_is_idempotent(api: Api, sessionmaker: Sessions) -> None:
    university_id = await api.onboard()
    result = await api.app.state.sync_service.sync(university_id)
    assert result.status is SyncStatus.OK
    assert all(
        c.created == 0 and c.updated == 0 and c.removed == 0 for c in result.counts.values()
    ), result.counts
    async with sessionmaker() as session:
        assert await count(session, Student) == 4
        assert await count(session, SectionEnrollment) == 6


async def test_sis_changes_are_reflected(api: Api, sessionmaker: Sessions) -> None:
    university_id = await api.onboard()
    data = api.sis.data

    data["students"][0]["name"] = "Student One Renamed"
    data["students"][1]["status"] = "inactive"
    data["rosters"]["S1"] = ["ST1"]  # ST2 dropped from S1 in the SIS
    data["schedules"]["S3"] = data["schedules"]["S3"][:1]  # Thursday slot removed
    data["assignments"]["I1"] = ["S1"]  # I1 no longer teaches S2
    data["assignments"]["I2"] = ["S3", "S2"]
    data["sections"]["C1"][1]["instructor_id"] = "I2"

    result = await api.app.state.sync_service.sync(university_id)
    assert result.status is SyncStatus.OK
    assert result.counts["students"].updated == 2
    assert result.counts["enrollments"].removed == 1
    assert result.counts["schedules"].removed == 1
    assert result.counts["instructor_assignments"].created == 1
    assert result.counts["instructor_assignments"].removed == 1

    async with sessionmaker() as session:
        renamed = await session.scalar(select(Student).where(Student.sis_student_id == "ST1"))
        inactive = await session.scalar(select(Student).where(Student.sis_student_id == "ST2"))
        assert renamed is not None
        assert renamed.name == "Student One Renamed"
        assert inactive is not None
        assert inactive.status is StudentStatus.INACTIVE

        dropped = await enrollment_status(session, "S1", "ST2")
        assert dropped is not None
        assert dropped.status is EnrollmentStatus.DROPPED
        assert dropped.dropped_at is not None  # history kept, never deleted

        assert await count(session, SectionSchedule) == 3
        pairs = (
            await session.execute(
                select(Instructor.sis_instructor_id, CourseSection.sis_section_id)
                .join(InstructorAssignment, InstructorAssignment.instructor_id == Instructor.id)
                .join(CourseSection, InstructorAssignment.section_id == CourseSection.id)
            )
        ).all()
        assert sorted(tuple(p) for p in pairs) == [("I1", "S1"), ("I2", "S2"), ("I2", "S3")]

    # Re-enrolled in the SIS → enrolled again locally.
    data["rosters"]["S1"] = ["ST1", "ST2"]
    result = await api.app.state.sync_service.sync(university_id)
    assert result.counts["enrollments"].updated == 1
    async with sessionmaker() as session:
        again = await enrollment_status(session, "S1", "ST2")
        assert again is not None
        assert again.status is EnrollmentStatus.ENROLLED
        assert again.dropped_at is None


async def test_unreachable_sis_records_failure_and_writes_nothing(
    api: Api, sessionmaker: Sessions
) -> None:
    university_id = await api.onboard(sync=False)
    api.sis.down = True
    result = await api.app.state.sync_service.sync(university_id)

    assert result.status is SyncStatus.FAILED
    assert result.error_kind == "sis_unavailable"
    async with sessionmaker() as session:
        university = await session.get(University, university_id)
        assert university is not None
        assert university.last_sync_status is SyncStatus.FAILED
        assert university.last_sync_error
        assert university.last_synced_at is None
        assert await count(session, Student) == 0


async def test_contract_violation_mid_snapshot_rolls_back_everything(
    api: Api, sessionmaker: Sessions
) -> None:
    university_id = await api.onboard()
    api.sis.data["students"][0]["name"] = "Should Not Be Saved"
    api.sis.data["rosters"]["S3"] = ["ST1", "GHOST"]  # unknown student in a roster

    result = await api.app.state.sync_service.sync(university_id)
    assert result.status is SyncStatus.FAILED
    assert result.error_kind == "sis_contract_error"
    async with sessionmaker() as session:
        student = await session.scalar(select(Student).where(Student.sis_student_id == "ST1"))
        assert student is not None
        assert student.name == "Student 1"  # rolled back
        university = await session.get(University, university_id)
        assert university is not None
        assert university.last_sync_status is SyncStatus.FAILED
        assert university.last_synced_at is not None  # the earlier successful sync is kept


async def test_sync_only_touches_its_own_university(api: Api, sessionmaker: Sessions) -> None:
    await api.onboard()
    async with sessionmaker() as session:
        other = University(id=uuid.uuid4(), sis_university_id="U-OTHER", timezone="UTC")
        session.add(other)
        await session.commit()
    result = await api.app.state.sync_service.sync(other.id)
    assert result.status is SyncStatus.FAILED  # the fake SIS doesn't know U-OTHER (404)
    assert result.error_kind == "sis_error"
    async with sessionmaker() as session:
        assert await count(session, Course) == 2
        assert await count(session, Semester) == 1
