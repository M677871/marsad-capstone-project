"""Schema-level guarantees: migrations match the models, and key invariants live in the database."""

import os
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.enums import (
    AttendanceStatus,
    DropPromptStatus,
    ProctoringEventType,
    ProctoringReviewStatus,
    SessionSource,
    StudentStatus,
)
from app.features.enrollment.models import EMBEDDING_DIMENSIONS
from app.models import (
    Attendance,
    AttendanceSession,
    Course,
    CourseSection,
    DropDecisionPrompt,
    ExamSession,
    FaceEmbedding,
    ProctoringEvent,
    Semester,
    Student,
    University,
)
from tests.conftest import BACKEND_DIR, TEST_ENV

NOW = datetime.now(UTC)


def test_models_and_migrations_are_in_sync() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "check"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_ENV["DATABASE_URL"]},
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "No new upgrade operations detected" in output


@dataclass
class Rows:
    university: University
    semester: Semester
    course: Course
    section: CourseSection
    student: Student


async def _base_rows(session: AsyncSession) -> Rows:
    university = University(id=uuid.uuid4(), sis_university_id="U", timezone="UTC")
    semester = Semester(
        id=uuid.uuid4(),
        university_id=university.id,
        sis_semester_id="SEM",
        name="Fall",
        start_date=date(2026, 9, 1),
        end_date=date(2026, 12, 31),
        synced_at=NOW,
    )
    course = Course(
        id=uuid.uuid4(),
        university_id=university.id,
        sis_course_id="C",
        course_code="CS1",
        course_name="Intro",
        synced_at=NOW,
    )
    section = CourseSection(
        id=uuid.uuid4(),
        university_id=university.id,
        sis_section_id="S",
        course_id=course.id,
        semester_id=semester.id,
        section_name="A",
        synced_at=NOW,
    )
    student = Student(
        id=uuid.uuid4(),
        university_id=university.id,
        sis_student_id="ST",
        sis_user_id="USR",
        name="Stu",
        student_number="1",
        email="s@x.example",
        status=StudentStatus.ACTIVE,
        synced_at=NOW,
    )
    # Plain foreign keys (no relationship()) are not ordered by the unit of work: insert parents
    # first.
    session.add(university)
    await session.flush()
    session.add_all([semester, course, student])
    await session.flush()
    session.add(section)
    await session.commit()
    return Rows(university, semester, course, section, student)


async def test_ai_attendance_marks_must_carry_confidence(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rows = await _base_rows(session)
        attendance_session = AttendanceSession(
            id=uuid.uuid4(),
            university_id=rows.university.id,
            course_id=rows.course.id,
            section_ids=[rows.section.id],
            source=SessionSource.SCHEDULE,
            session_date=NOW.date(),
            start_time=NOW,
            end_time=NOW + timedelta(hours=1),
            started_by="USR-I",
        )
        session.add(attendance_session)
        await session.commit()

        session.add(
            Attendance(
                session_id=attendance_session.id,
                student_id=rows.student.id,
                section_id=rows.section.id,
                timestamp=NOW,
                status=AttendanceStatus.PRESENT,
                confidence=None,
                marked_by="ai",
            )
        )
        with pytest.raises(IntegrityError, match="ai_mark_has_confidence"):
            await session.commit()


async def test_human_marks_do_not_need_confidence(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rows = await _base_rows(session)
        attendance_session = AttendanceSession(
            id=uuid.uuid4(),
            university_id=rows.university.id,
            course_id=rows.course.id,
            section_ids=[rows.section.id],
            source=SessionSource.SCHEDULE,
            session_date=NOW.date(),
            start_time=NOW,
            end_time=NOW + timedelta(hours=1),
            started_by="USR-I",
        )
        session.add(attendance_session)
        await session.flush()
        session.add(
            Attendance(
                session_id=attendance_session.id,
                student_id=rows.student.id,
                section_id=rows.section.id,
                timestamp=NOW,
                status=AttendanceStatus.ABSENT,
                marked_by="instructor:USR-I",
            )
        )
        await session.commit()


async def test_proctoring_review_requires_a_recorded_human_reviewer(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rows = await _base_rows(session)
        exam = ExamSession(
            id=uuid.uuid4(),
            university_id=rows.university.id,
            course_section_ids=[rows.section.id],
            created_by="USR-I",
            start_time=NOW,
            scheduled_end=NOW + timedelta(hours=2),
        )
        session.add(exam)
        await session.commit()

        session.add(
            ProctoringEvent(
                exam_session_id=exam.id,
                camera_id="cam-1",
                event_type=ProctoringEventType.PHONE_DETECTED,
                confidence=0.8,
                timestamp=NOW,
                review_status=ProctoringReviewStatus.CONFIRMED,
                reviewed_by=None,
            )
        )
        with pytest.raises(IntegrityError, match="reviewer_recorded"):
            await session.commit()


async def test_only_one_open_drop_prompt_per_student_course_semester(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rows = await _base_rows(session)

        def prompt(status: DropPromptStatus) -> DropDecisionPrompt:
            return DropDecisionPrompt(
                student_id=rows.student.id,
                course_id=rows.course.id,
                section_id=rows.section.id,
                semester_id=rows.semester.id,
                absence_count=6,
                status=status,
            )

        session.add_all([prompt(DropPromptStatus.NO), prompt(DropPromptStatus.PENDING)])
        await session.commit()  # one decided prompt plus one open prompt is fine

        session.add(prompt(DropPromptStatus.SIS_FAILED))
        with pytest.raises(IntegrityError, match="uq_drop_decision_prompts_open"):
            await session.commit()


async def test_pgvector_cosine_search_through_the_orm(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rows = await _base_rows(session)
        unit_x = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
        unit_y = [0.0, 1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
        session.add_all(
            [
                FaceEmbedding(student_id=rows.student.id, embedding=unit_x, model_version="v1"),
                FaceEmbedding(student_id=rows.student.id, embedding=unit_y, model_version="v1"),
            ]
        )
        await session.commit()

        query = [0.9, 0.1] + [0.0] * (EMBEDDING_DIMENSIONS - 2)
        distance = FaceEmbedding.embedding.cosine_distance(query)  # type: ignore[attr-defined]
        nearest = (
            await session.execute(
                select(FaceEmbedding.embedding, distance.label("distance"))
                .where(FaceEmbedding.model_version == "v1")
                .order_by(distance)
            )
        ).all()
        assert [float(v) for v in nearest[0].embedding[:2]] == [1.0, 0.0]
        assert nearest[0].distance < nearest[1].distance


async def test_wrong_embedding_dimensions_are_rejected(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        rows = await _base_rows(session)
        session.add(
            FaceEmbedding(student_id=rows.student.id, embedding=[0.1, 0.2, 0.3], model_version="v1")
        )
        with pytest.raises(DBAPIError, match="512"):
            await session.commit()
