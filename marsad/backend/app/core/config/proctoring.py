"""Settings group: exam proctoring."""

from pydantic import Field
from pydantic_settings import BaseSettings


class ProctoringSettings(BaseSettings):
    """Exam proctoring: stock YOLO, how long each condition must hold, camera codes."""

    # --- Exam proctoring (Phase 8) ---------------------------------------------------------
    # Stock pretrained YOLO (D-ML-4, AGPL-3.0). Downloaded once on first use; nothing is trained.
    yolo_weights: str = "yolo11n.pt"
    yolo_image_size: int = Field(default=640, ge=320, le=1280)
    yolo_person_confidence: float = Field(default=0.35, ge=0.0, le=1.0)
    # Lower than people: phones are small and half-hidden, and a missed one costs more than a
    # calculator shown to an instructor for a second.
    yolo_phone_confidence: float = Field(default=0.25, ge=0.0, le=1.0)

    # How long each §4.5 condition must HOLD before it is worth telling anyone. Seconds, not
    # frames: the frame rate depends on how full the room is.
    # Long on purpose — students look down to write, and a short value flags the whole hall.
    proctor_face_not_visible_seconds: float = Field(default=25.0, gt=0)
    proctor_multiple_persons_seconds: float = Field(default=6.0, gt=0)
    proctor_phone_seconds: float = Field(default=3.0, gt=0)
    #: Quiet period per (student, condition) after an event closes.
    proctor_cooldown_seconds: float = Field(default=60.0, ge=0)
    #: How long a room-camera pairing code stays usable.
    camera_code_minutes: int = Field(default=180, ge=1)
