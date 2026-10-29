"""Biometric face embeddings — exclusively Mrsad's responsibility, never stored in an SIS (§4.3).

Plus what keeps one face to one identity (2026-10-14): the SHA-256 of each enrollment photo's
file, unique per university, and the pairs of students a director confirmed are different people
although their faces are close (twins). Neither holds an image.
"""

from app.features.enrollment.models.confirmed_distinct_pair import ConfirmedDistinctPair
from app.features.enrollment.models.face_embedding import EMBEDDING_DIMENSIONS, FaceEmbedding
from app.features.enrollment.models.face_photo_hash import FacePhotoHash

__all__ = ["EMBEDDING_DIMENSIONS", "ConfirmedDistinctPair", "FaceEmbedding", "FacePhotoHash"]
