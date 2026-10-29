"""Synchronizes a university's reference data from the SIS into Mrsad (IMPLEMENTATION_PLAN §8).

Reads go through `sis_client` only, using the spec §3.5 endpoints. A sync:

1. fetches a complete snapshot from the SIS first (no DB writes), then
2. applies it in ONE transaction while holding a row lock on the university.

A failure at any point (SIS unreachable, SIS error, contract mismatch) writes nothing except the
failure itself on the university row, so Mrsad never holds a half-synced roster.

Upserts are keyed by SIS ids. Nothing with history is hard-deleted: enrollments missing from the
SIS roster are marked `dropped`. Section schedules and instructor assignments mirror the SIS
exactly, since they are current configuration rather than history.
"""

import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import Base
from app.core.enums import DayOfWeek, EnrollmentStatus, StudentStatus, SyncStatus
from app.core.reference.models.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
    SectionSchedule,
    Semester,
)
from app.core.reference.models.people import Instructor, Student
from app.core.reference.models.tenant import University
from app.core.sis_client import (
    SISAssignedSection,
    SISContractError,
    SISCourse,
    SISDirectory,
    SISError,
    SISInstructor,
    SISResponseError,
    SISScheduleEntry,
    SISSection,
    SISSemester,
    SISStudent,
    SISUnavailableError,
    SISUniversity,
)

logger = logging.getLogger("app.core.reference.sync")

ENTITIES = (
    "semesters",
    "students",
    "instructors",
    "courses",
    "sections",
    "schedules",
    "instructor_assignments",
    "enrollments",
)
MAX_ERROR_LENGTH = 2000

SyncErrorKind = Literal["sis_unavailable", "sis_error", "sis_contract_error"]


@dataclass
class EntityCounts:
    created: int = 0
    updated: int = 0
    # For enrollments: newly marked dropped. For schedules/assignments: rows removed.
    removed: int = 0


@dataclass
class SyncResult:
    university_id: uuid.UUID
    status: SyncStatus
    started_at: datetime
    finished_at: datetime
    counts: dict[str, EntityCounts] = field(default_factory=dict)
    error: str | None = None
    error_kind: SyncErrorKind | None = None
    sis_status_code: int | None = None


@dataclass(frozen=True)
class SISSnapshot:
    university: SISUniversity
    semesters: list[SISSemester]
    students: list[SISStudent]
    instructors: list[SISInstructor]
    courses: list[SISCourse]
    sections: list[SISSection]
    schedules: dict[str, list[SISScheduleEntry]]
    rosters: dict[str, list[str]]
    assignments: dict[str, list[SISAssignedSection]]


def utcnow() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------------------------
# Fetch
# --------------------------------------------------------------------------------------------


async def _run_all[T](coros: list[Coroutine[Any, Any, T]]) -> list[T]:
    """Runs SIS calls concurrently; the first SIS failure cancels the rest and is re-raised."""
    tasks: list[asyncio.Task[T]] = []
    failure: SISError | None = None
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(coro) for coro in coros]
    except* SISError as errors:
        first = errors.exceptions[0]
        failure = first if isinstance(first, SISError) else SISError(str(first))
    if failure is not None:
        raise failure
    return [task.result() for task in tasks]


async def fetch_snapshot(client: SISDirectory, sis_university_id: str) -> SISSnapshot:
    university = await client.get_university(sis_university_id)
    semesters = await client.list_semesters(sis_university_id)
    students = await client.list_students(sis_university_id)
    instructors = await client.list_instructors(sis_university_id)
    courses = await client.list_courses(sis_university_id)

    sections = [
        section
        for course_sections in await _run_all([client.list_sections(c.id) for c in courses])
        for section in course_sections
    ]
    schedules = await _run_all([client.get_schedule(s.id) for s in sections])
    rosters = await _run_all([client.get_roster(s.id) for s in sections])
    assignments = await _run_all([client.list_assigned_sections(i.id) for i in instructors])

    return SISSnapshot(
        university=university,
        semesters=semesters,
        students=students,
        instructors=instructors,
        courses=courses,
        sections=sections,
        schedules={s.id: rows for s, rows in zip(sections, schedules, strict=True)},
        rosters={s.id: ids for s, ids in zip(sections, rosters, strict=True)},
        assignments={i.id: rows for i, rows in zip(instructors, assignments, strict=True)},
    )


# --------------------------------------------------------------------------------------------
# Apply
# --------------------------------------------------------------------------------------------


def _upsert[M: Base](
    session: AsyncSession,
    existing: dict[str, M],
    key: str,
    *,
    model: type[M],
    identity: dict[str, Any],
    values: dict[str, Any],
    counts: EntityCounts,
    now: datetime,
) -> M:
    """Creates (with `identity` + `values`) or updates (`values` only) the row for `key`."""
    obj = existing.get(key)
    if obj is None:
        obj = model(id=uuid.uuid4(), **identity, **values, synced_at=now)
        session.add(obj)
        existing[key] = obj
        counts.created += 1
        return obj
    if any(getattr(obj, name) != value for name, value in values.items()):
        for name, value in values.items():
            setattr(obj, name, value)
        counts.updated += 1
    setattr(obj, "synced_at", now)  # noqa: B010
    return obj


async def apply_snapshot(
    session: AsyncSession, university: University, snapshot: SISSnapshot, now: datetime
) -> dict[str, EntityCounts]:
    counts = {name: EntityCounts() for name in ENTITIES}
    uid = university.id
    if snapshot.university.id != university.sis_university_id:
        raise SISContractError("SIS returned a different university than the one requested")
    university.name = snapshot.university.name

    # Semesters -------------------------------------------------------------------------------
    semesters = {
        s.sis_semester_id: s
        for s in await session.scalars(select(Semester).where(Semester.university_id == uid))
    }
    for sem in snapshot.semesters:
        _upsert(
            session,
            semesters,
            sem.id,
            model=Semester,
            identity={"university_id": uid, "sis_semester_id": sem.id},
            values={"name": sem.name, "start_date": sem.start_date, "end_date": sem.end_date},
            counts=counts["semesters"],
            now=now,
        )
    # Explicit flushes after each group: these models have plain foreign keys (no relationship()
    # for the unit of work to order by), so parents must be inserted before their children.
    await session.flush()

    # Students and instructors ----------------------------------------------------------------
    students = {
        s.sis_student_id: s
        for s in await session.scalars(select(Student).where(Student.university_id == uid))
    }
    for stu in snapshot.students:
        _upsert(
            session,
            students,
            stu.id,
            model=Student,
            identity={"university_id": uid, "sis_student_id": stu.id},
            values={
                "sis_user_id": stu.user_id,
                "name": stu.name,
                "student_number": stu.student_number,
                "email": stu.email,
                "phone": stu.phone,
                "status": StudentStatus(stu.status),
            },
            counts=counts["students"],
            now=now,
        )

    instructors = {
        i.sis_instructor_id: i
        for i in await session.scalars(select(Instructor).where(Instructor.university_id == uid))
    }
    for ins in snapshot.instructors:
        _upsert(
            session,
            instructors,
            ins.id,
            model=Instructor,
            identity={"university_id": uid, "sis_instructor_id": ins.id},
            values={
                "sis_user_id": ins.user_id,
                "name": ins.name,
                "email": ins.email,
                "phone": ins.phone,
            },
            counts=counts["instructors"],
            now=now,
        )
    await session.flush()

    # Courses and sections --------------------------------------------------------------------
    courses = {
        c.sis_course_id: c
        for c in await session.scalars(select(Course).where(Course.university_id == uid))
    }
    for crs in snapshot.courses:
        _upsert(
            session,
            courses,
            crs.id,
            model=Course,
            identity={"university_id": uid, "sis_course_id": crs.id},
            values={"course_code": crs.course_code, "course_name": crs.course_name},
            counts=counts["courses"],
            now=now,
        )
    await session.flush()

    sections = {
        s.sis_section_id: s
        for s in await session.scalars(
            select(CourseSection).where(CourseSection.university_id == uid)
        )
    }
    for sec in snapshot.sections:
        course = courses.get(sec.course_id)
        semester = semesters.get(sec.semester_id)
        if course is None or semester is None:
            raise SISContractError(f"Section {sec.id} references an unknown course or semester")
        instructor = instructors.get(sec.instructor_id) if sec.instructor_id else None
        if sec.instructor_id and instructor is None:
            raise SISContractError(f"Section {sec.id} references unknown instructor")
        _upsert(
            session,
            sections,
            sec.id,
            model=CourseSection,
            identity={"university_id": uid, "sis_section_id": sec.id},
            values={
                "course_id": course.id,
                "semester_id": semester.id,
                "instructor_id": instructor.id if instructor else None,
                "section_name": sec.section_name,
                "room": sec.room,
            },
            counts=counts["sections"],
            now=now,
        )
    await session.flush()

    snapshot_section_ids = {sections[s.id].id for s in snapshot.sections}

    # Weekly schedules (mirror the SIS exactly) -----------------------------------------------
    schedule_rows = await session.scalars(
        select(SectionSchedule)
        .join(CourseSection, SectionSchedule.section_id == CourseSection.id)
        .where(CourseSection.university_id == uid)
    )
    schedules: dict[str, SectionSchedule] = {
        f"{row.section_id}:{row.sis_schedule_id}": row for row in schedule_rows
    }
    desired_schedule_keys: set[str] = set()
    for sec in snapshot.sections:
        local_section = sections[sec.id]
        for entry in snapshot.schedules[sec.id]:
            if entry.section_id != sec.id:
                raise SISContractError(f"Schedule entry {entry.id} belongs to another section")
            key = f"{local_section.id}:{entry.id}"
            desired_schedule_keys.add(key)
            _upsert(
                session,
                schedules,
                key,
                model=SectionSchedule,
                identity={"section_id": local_section.id, "sis_schedule_id": entry.id},
                values={
                    "day_of_week": DayOfWeek(entry.day_of_week),
                    "start_time": entry.start_time,
                    "end_time": entry.end_time,
                },
                counts=counts["schedules"],
                now=now,
            )
    for key, row in schedules.items():
        if row.section_id in snapshot_section_ids and key not in desired_schedule_keys:
            await session.delete(row)
            counts["schedules"].removed += 1

    # Instructor assignments (mirror the SIS exactly) -----------------------------------------
    existing_assignments = {
        (a.instructor_id, a.section_id): a
        for a in await session.scalars(
            select(InstructorAssignment)
            .join(Instructor, InstructorAssignment.instructor_id == Instructor.id)
            .where(Instructor.university_id == uid)
        )
    }
    desired_assignments: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for sis_instructor_id, assigned in snapshot.assignments.items():
        instructor_id = instructors[sis_instructor_id].id
        for assigned_section in assigned:
            local = sections.get(assigned_section.id)
            if local is None:
                raise SISContractError(
                    f"Assignment references unknown section {assigned_section.id}"
                )
            desired_assignments.add((instructor_id, local.id))
    snapshot_instructor_ids = {instructors[i.id].id for i in snapshot.instructors}
    for pair in desired_assignments:
        assignment = existing_assignments.get(pair)
        if assignment is None:
            session.add(
                InstructorAssignment(instructor_id=pair[0], section_id=pair[1], synced_at=now)
            )
            counts["instructor_assignments"].created += 1
        else:
            assignment.synced_at = now
    for pair, assignment in existing_assignments.items():
        if pair[0] in snapshot_instructor_ids and pair not in desired_assignments:
            await session.delete(assignment)
            counts["instructor_assignments"].removed += 1

    # Enrollments (roster = currently enrolled; absence from it means dropped) ----------------
    enrollment_rows = await session.scalars(
        select(SectionEnrollment)
        .join(CourseSection, SectionEnrollment.section_id == CourseSection.id)
        .where(CourseSection.university_id == uid)
    )
    enrollments = {(e.section_id, e.student_id): e for e in enrollment_rows}
    enrolled_now: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for sec in snapshot.sections:
        section_id = sections[sec.id].id
        for sis_student_id in snapshot.rosters[sec.id]:
            student = students.get(sis_student_id)
            if student is None:
                raise SISContractError(f"Roster of section {sec.id} lists unknown student")
            pair = (section_id, student.id)
            enrolled_now.add(pair)
            enrollment = enrollments.get(pair)
            if enrollment is None:
                session.add(
                    SectionEnrollment(
                        id=uuid.uuid4(),
                        section_id=section_id,
                        student_id=student.id,
                        status=EnrollmentStatus.ENROLLED,
                        first_synced_at=now,
                        synced_at=now,
                    )
                )
                counts["enrollments"].created += 1
            else:
                if enrollment.status != EnrollmentStatus.ENROLLED:
                    enrollment.status = EnrollmentStatus.ENROLLED
                    enrollment.dropped_at = None
                    counts["enrollments"].updated += 1
                enrollment.synced_at = now
    for pair, enrollment in enrollments.items():
        if (
            pair[0] in snapshot_section_ids
            and pair not in enrolled_now
            and enrollment.status == EnrollmentStatus.ENROLLED
        ):
            enrollment.status = EnrollmentStatus.DROPPED
            enrollment.dropped_at = now
            enrollment.synced_at = now
            counts["enrollments"].removed += 1

    university.last_sync_attempt_at = now
    university.last_synced_at = now
    university.last_sync_status = SyncStatus.OK
    university.last_sync_error = None
    return counts


# --------------------------------------------------------------------------------------------
# Service
# --------------------------------------------------------------------------------------------


def _error_kind(error: SISError) -> SyncErrorKind:
    if isinstance(error, SISUnavailableError):
        return "sis_unavailable"
    if isinstance(error, SISContractError):
        return "sis_contract_error"
    return "sis_error"


class SyncService:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        sis_client: SISDirectory,
        *,
        lazy_min_interval_seconds: float,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._sis = sis_client
        self._lazy_min_interval = lazy_min_interval_seconds
        self._clock = clock
        # Coalesces concurrent syncs of one university within this (single-worker) process;
        # the DB row lock in apply_snapshot protects across processes.
        self._locks: defaultdict[uuid.UUID, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def sync(self, university_id: uuid.UUID) -> SyncResult:
        async with self._locks[university_id]:
            return await self._sync(university_id)

    async def lazy_sync(self, university_id: uuid.UUID) -> None:
        """Syncs unless an attempt happened very recently (e.g. while waiting for the lock)."""
        async with self._locks[university_id]:
            async with self._sessionmaker() as session:
                university = await session.get(University, university_id)
            if university is None:
                return
            last = university.last_sync_attempt_at
            if (
                last is not None
                and (self._clock() - last).total_seconds() < self._lazy_min_interval
            ):
                return
            await self._sync(university_id)

    async def _sync(self, university_id: uuid.UUID) -> SyncResult:
        started = self._clock()
        async with self._sessionmaker() as session:
            university = await session.get(University, university_id)
            if university is None:
                raise LookupError(f"University {university_id} is not onboarded")
            sis_university_id = university.sis_university_id

        try:
            snapshot = await fetch_snapshot(self._sis, sis_university_id)
            async with self._sessionmaker() as session:
                locked = await session.scalar(
                    select(University).where(University.id == university_id).with_for_update()
                )
                if locked is None:
                    raise LookupError(f"University {university_id} is not onboarded")
                now = self._clock()
                counts = await apply_snapshot(session, locked, snapshot, now)
                await session.commit()
        except SISError as error:
            await self._record_failure(university_id, error, started)
            logger.warning("SIS sync failed for university %s: %s", university_id, error)
            return SyncResult(
                university_id=university_id,
                status=SyncStatus.FAILED,
                started_at=started,
                finished_at=self._clock(),
                error=str(error),
                error_kind=_error_kind(error),
                sis_status_code=error.status_code if isinstance(error, SISResponseError) else None,
            )

        logger.info("SIS sync completed for university %s", university_id)
        return SyncResult(
            university_id=university_id,
            status=SyncStatus.OK,
            started_at=started,
            finished_at=self._clock(),
            counts=counts,
        )

    async def _record_failure(
        self, university_id: uuid.UUID, error: SISError, attempted_at: datetime
    ) -> None:
        async with self._sessionmaker() as session:
            university = await session.get(University, university_id)
            if university is None:
                return
            university.last_sync_attempt_at = attempted_at
            university.last_sync_status = SyncStatus.FAILED
            university.last_sync_error = str(error)[:MAX_ERROR_LENGTH]
            await session.commit()
