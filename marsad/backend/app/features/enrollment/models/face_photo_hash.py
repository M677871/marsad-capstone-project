import uuid

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class FacePhotoHash(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The SHA-256 of an enrollment photo's file: never the photo, which is not stored (§4.3)."""

    __tablename__ = "face_photo_hashes"
    __table_args__ = (
        UniqueConstraint("university_id", "sha256"),
        Index("ix_face_photo_hashes_student_id", "student_id"),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    sha256: Mapped[str] = mapped_column(String(64))
