from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import ColumnElement, false, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import QueryableAttribute

from app.core.enums import EnrollmentStatus, StudentStatus
from app.core.reference.models.academic import Course, CourseSection, SectionEnrollment
from app.core.reference.models.people import Student
from app.features.enrollment.models import FaceEmbedding

MAX_QUERY_LENGTH = 100
MAX_WORDS = 8
MAX_PAGE = 200

EnrollmentState = Literal["enrolled", "not_enrolled", "needs_review"]

_ESCAPE = "\\"


def query_words(q: str | None) -> list[str]:
    """The search words: trimmed, split on whitespace, empties dropped, at most MAX_WORDS."""
    return (q or "").split()[:MAX_WORDS]


def _literal(word: str) -> str:
    return (
        word.replace(_ESCAPE, _ESCAPE * 2).replace("%", _ESCAPE + "%").replace("_", _ESCAPE + "_")
    )


def _contains(column: QueryableAttribute[Any], word: str) -> ColumnElement[bool]:
    return column.ilike(f"%{_literal(word)}%", escape=_ESCAPE)


def _matches(word: str) -> ColumnElement[bool]:
    in_a_section = Student.id.in_(
        select(SectionEnrollment.student_id)
        .join(CourseSection, CourseSection.id == SectionEnrollment.section_id)
        .join(Course, Course.id == CourseSection.course_id)
        .where(
            SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            or_(_contains(Course.course_code, word), _contains(CourseSection.section_name, word)),
        )
    )
    return or_(
        _contains(Student.name, word),
        _contains(Student.student_number, word),
        _contains(Student.sis_student_id, word),
        _contains(Student.email, word),
        _contains(Student.phone, word),
        in_a_section,
    )


@dataclass(frozen=True)
class StudentRow:
    student: Student
    photo_count: int
    model_version: str | None


async def find_students(
    session: AsyncSession,
    *,
    university_id: uuid.UUID,
    current_model_version: str | None,
    q: str | None = None,
    state: EnrollmentState | None = None,
    section_id: uuid.UUID | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[list[StudentRow], int]:
    """The matching students of this university, a page of them, and how many match in all."""
    photos = (
        select(
            FaceEmbedding.student_id.label("student_id"),
            func.count(FaceEmbedding.id).label("photo_count"),
            func.max(FaceEmbedding.model_version).label("model_version"),
        )
        .join(Student, Student.id == FaceEmbedding.student_id)
        .where(Student.university_id == university_id)
        .group_by(FaceEmbedding.student_id)
        .subquery()
    )
    statement = (
        select(Student, photos.c.photo_count, photos.c.model_version)
        .outerjoin(photos, photos.c.student_id == Student.id)
        .where(Student.university_id == university_id, Student.status == StudentStatus.ACTIVE)
    )
    for word in query_words(q):
        statement = statement.where(_matches(word))

    enrolled = photos.c.photo_count.is_not(None)
    current = (
        photos.c.model_version == current_model_version
        if current_model_version is not None
        else false()
    )
    if state == "not_enrolled":
        statement = statement.where(photos.c.photo_count.is_(None))
    elif state == "enrolled":
        statement = statement.where(enrolled, current)
    elif state == "needs_review":
        statement = statement.where(
            enrolled,
            photos.c.model_version != current_model_version
            if current_model_version is not None
            else true(),
        )

    if section_id is not None:
        statement = statement.where(
            select(SectionEnrollment.id)
            .where(
                SectionEnrollment.student_id == Student.id,
                SectionEnrollment.section_id == section_id,
                SectionEnrollment.status == EnrollmentStatus.ENROLLED,
            )
            .exists()
        )

    total = await session.scalar(select(func.count()).select_from(statement.subquery()))
    statement = statement.order_by(Student.name, Student.id).offset(offset)
    if limit is not None:
        statement = statement.limit(limit)
    rows = (await session.execute(statement)).all()
    return [StudentRow(row[0], int(row[1] or 0), row[2]) for row in rows], int(total or 0)
