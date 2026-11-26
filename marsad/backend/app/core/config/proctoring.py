from pydantic import Field
from pydantic_settings import BaseSettings


class ProctoringSettings(BaseSettings):
    """Exam proctoring: stock YOLO, how long each condition must hold, camera codes."""

    yolo_weights: str = "yolo11n.pt"
    yolo_image_size: int = Field(default=640, ge=320, le=1280)
    yolo_person_confidence: float = Field(default=0.35, ge=0.0, le=1.0)
    yolo_phone_confidence: float = Field(default=0.25, ge=0.0, le=1.0)

    proctor_face_not_visible_seconds: float = Field(default=25.0, gt=0)
    proctor_multiple_persons_seconds: float = Field(default=6.0, gt=0)
    proctor_phone_seconds: float = Field(default=3.0, gt=0)
    proctor_cooldown_seconds: float = Field(default=60.0, ge=0)
    camera_code_minutes: int = Field(default=180, ge=1)
