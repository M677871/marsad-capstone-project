"""Two students a director confirmed are different people although their faces are close."""

import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class ConfirmedDistinctPair(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Two students a director confirmed are different people although their faces are close.

    Identical twins are the reason: the stock model cannot reliably tell them apart, so the
    duplicate check would block the second twin's enrollment. The director's written reason is
    the record of that judgement. Once a pair is confirmed, enrolling either student does not ask
    about the other again (a shared photograph is still refused), and attendance sends their
    close calls to the instructor (TWIN_REVIEW_MARGIN). Stored in a canonical order
    (`student_a_id < student_b_id`), once per university.
    """

    __tablename__ = "confirmed_distinct_pairs"
    __table_args__ = (
        # Named explicitly: the convention's name would pass Postgres's 63-character limit.
        UniqueConstraint(
            "university_id", "student_a_id", "student_b_id", name="uq_confirmed_distinct_pairs_pair"
        ),
        CheckConstraint("student_a_id < student_b_id", name="canonical_order"),
        Index("ix_confirmed_distinct_pairs_student_b_id", "student_b_id"),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    student_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    student_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    #: The director's SIS user id (directors have no local row), as every audit column records.
    confirmed_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    reason: Mapped[str] = mapped_column(Text)
    #: How close the two faces were when the director confirmed it.
    similarity: Mapped[float] = mapped_column(Float)
