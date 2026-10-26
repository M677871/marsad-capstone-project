"""Biometric face embeddings — exclusively Mrsad's responsibility, never stored in an SIS (§4.3).

Plus what keeps one face to one identity (2026-10-14): the SHA-256 of each enrollment photo's
file, unique per university, and the pairs of students a director confirmed are different people
although their faces are close (twins). Neither holds an image.
"""

import uuid
from collections.abc import Sequence

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.orm import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin

EMBEDDING_DIMENSIONS = 512


class FaceEmbedding(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "face_embeddings"
    __table_args__ = (
        Index("ix_face_embeddings_student_model", "student_id", "model_version"),
        # Approximate nearest-neighbour index for cosine similarity search at scale.
        Index(
            "ix_face_embeddings_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    embedding: Mapped[Sequence[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    # SHA-256 of the checkpoint that produced this embedding; embeddings from different
    # model versions are never compared.
    model_version: Mapped[str] = mapped_column(String(64))


class FacePhotoHash(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The SHA-256 of an enrollment photo's file: never the photo, which is not stored (§4.3).

    Unique per university, so one photograph can stand for one student only — the first tier of
    the duplicate check, and its last safety net. One row per distinct file a student was
    enrolled from; replaced with the enrollment and deleted with it. Enrollments made before
    2026-10-14 have none, so this tier cannot see them; the similarity tiers still do.
    """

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
