"""Students and instructors, synced read-mostly from the SIS (spec §4.9).

No passwords or credentials are ever stored for these roles.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import SIS_ID_LENGTH, Base, UUIDPrimaryKeyMixin, str_enum
from app.core.enums import StudentStatus


class Student(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("university_id", "sis_student_id"),
        Index("ix_students_university_sis_user", "university_id", "sis_user_id"),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    sis_student_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    sis_user_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    name: Mapped[str] = mapped_column(String(255))
    student_number: Mapped[str] = mapped_column(String(64))
    email: Mapped[str] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[StudentStatus] = mapped_column(str_enum(StudentStatus, "student_status"))
    synced_at: Mapped[datetime]


class Instructor(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "instructors"
    __table_args__ = (
        UniqueConstraint("university_id", "sis_instructor_id"),
        Index("ix_instructors_university_sis_user", "university_id", "sis_user_id"),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    sis_instructor_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    sis_user_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH))
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(32))
    synced_at: Mapped[datetime]
