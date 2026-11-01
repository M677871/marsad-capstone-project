"""Is an uploaded file a plausible photo? Pure: no database, no model, no image decoding."""

from dataclasses import dataclass

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


@dataclass(frozen=True)
class PhotoProblem:
    """Why one photo was refused. Identified by position — never by its content."""

    index: int
    code: str
    message: str


def unsupported_type(index: int, content_type: str | None) -> PhotoProblem | None:
    if content_type not in ALLOWED_IMAGE_TYPES:
        return PhotoProblem(
            index,
            "unsupported_type",
            f"{content_type or 'unknown type'} is not a supported image format",
        )
    return None


def unusable_payload(index: int, payload: bytes, max_bytes: int) -> PhotoProblem | None:
    """The size cap is checked on the bytes actually read, not on a client-supplied header."""
    if len(payload) > max_bytes:
        return PhotoProblem(index, "photo_too_large", f"Larger than {max_bytes // 1024 // 1024} MB")
    if not payload:
        return PhotoProblem(index, "empty_photo", "The file was empty")
    return None
