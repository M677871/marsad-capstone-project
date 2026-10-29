"""Academic structure synced from the SIS: semesters, courses, sections, schedules, rosters."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import SIS_ID_LENGTH, Base, UUIDPrimaryKeyMixin, str_enum
from app.core.enums import DayOfWeek, EnrollmentStatus
from app.core.reference.models.people import Instructor


class Semester(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "semesters"
    __table_args__ = (UniqueConstraint("university_id", "sis_semester_id"),)

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    sis_semester_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date]
    end_date: Mapped[date]
    synced_at: Mapped[datetime]


class Course(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "courses"
    __table_args__ = (UniqueConstraint("university_id", "sis_course_id"),)

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    sis_course_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    course_code: Mapped[str] = mapped_column(String(32))
    course_name: Mapped[str] = mapped_column(String(255))
    synced_at: Mapped[datetime]


class CourseSection(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "course_sections"
    __table_args__ = (
        UniqueConstraint("university_id", "sis_section_id"),
        Index("ix_course_sections_course_semester", "course_id", "semester_id"),
    )

    # Denormalized from the course so tenant scoping never needs a join.
    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    sis_section_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    semester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("semesters.id", ondelete="RESTRICT"))
    # The SIS's primary instructor for the section; RBAC uses instructor_assignments.
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instructors.id", ondelete="SET NULL"), index=True
    )
    section_name: Mapped[str] = mapped_column(String(32))
    room: Mapped[str | None] = mapped_column(String(100))
    synced_at: Mapped[datetime]

    course: Mapped[Course] = relationship(lazy="raise")
    semester: Mapped[Semester] = relationship(lazy="raise")
    instructor: Mapped[Instructor | None] = relationship(lazy="raise")


class SectionSchedule(UUIDPrimaryKeyMixin, Base):
    """A section's REGULAR weekly meeting time, in the university's local wall-clock time."""

    __tablename__ = "section_schedule"
    __table_args__ = (
        UniqueConstraint("section_id", "sis_schedule_id"),
        CheckConstraint("end_time > start_time", name="end_after_start"),
    )

    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="CASCADE")
    )
    sis_schedule_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    day_of_week: Mapped[DayOfWeek] = mapped_column(str_enum(DayOfWeek, "day_of_week"))
    start_time: Mapped[time]
    end_time: Mapped[time]
    synced_at: Mapped[datetime]


class InstructorAssignment(Base):
    """Which sections an instructor formally teaches — the basis of instructor scoping."""

    __tablename__ = "instructor_assignments"

    instructor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("instructors.id", ondelete="CASCADE"), primary_key=True
    )
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    synced_at: Mapped[datetime]


class SectionEnrollment(UUIDPrimaryKeyMixin, Base):
    """Local roster reference data. A drop updates this only after the SIS confirms (spec §4.6)."""

    __tablename__ = "section_enrollments"
    __table_args__ = (
        UniqueConstraint("section_id", "student_id"),
        Index("ix_section_enrollments_student_status", "student_id", "status"),
    )

    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="RESTRICT")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="RESTRICT"))
    status: Mapped[EnrollmentStatus] = mapped_column(
        str_enum(EnrollmentStatus, "enrollment_status")
    )
    first_synced_at: Mapped[datetime]
    dropped_at: Mapped[datetime | None]
    synced_at: Mapped[datetime]
