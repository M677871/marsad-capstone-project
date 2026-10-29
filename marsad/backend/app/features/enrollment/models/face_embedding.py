"""A student's face embeddings: Mrsad's alone, never stored in an SIS (spec §4.3)."""

import uuid
from collections.abc import Sequence

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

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
