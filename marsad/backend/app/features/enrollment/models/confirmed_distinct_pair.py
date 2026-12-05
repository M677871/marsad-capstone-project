import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class ConfirmedDistinctPair(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Two students a director confirmed are different people although their faces are close."""

    __tablename__ = "confirmed_distinct_pairs"
    __table_args__ = (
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
    confirmed_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    reason: Mapped[str] = mapped_column(Text)
    similarity: Mapped[float] = mapped_column(Float)
