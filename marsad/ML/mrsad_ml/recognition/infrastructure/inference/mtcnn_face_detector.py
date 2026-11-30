from __future__ import annotations

import numpy as np
import torch
from facenet_pytorch import MTCNN
from PIL import Image
from torch import Tensor

from mrsad_ml.recognition.config.face_detector_config import FaceDetectorConfig
from mrsad_ml.recognition.config.model_facts import IMAGE_SIZE
from mrsad_ml.recognition.domain.detected_face import DetectedFace
from mrsad_ml.recognition.rules.face_filter import has_search_scale, keeps_face


class MtcnnFaceDetector:
    """Wraps MTCNN."""

    def __init__(
        self,
        *,
        margin: int = FaceDetectorConfig.margin,
        min_face_size: int = FaceDetectorConfig.min_face_size,
        min_probability: float = FaceDetectorConfig.min_probability,
    ) -> None:
        self.min_probability = min_probability
        self.min_face_size = min_face_size
        self._mtcnn = MTCNN(
            image_size=IMAGE_SIZE,
            margin=margin,
            min_face_size=min_face_size,
            keep_all=True,
            post_process=False,
            select_largest=False,
            device=torch.device("cpu"),
        )

    @classmethod
    def from_config(cls, config: FaceDetectorConfig) -> MtcnnFaceDetector:
        return cls(
            margin=config.margin,
            min_face_size=config.min_face_size,
            min_probability=config.min_probability,
        )

    def crop(self, image: Image.Image, box: tuple[float, float, float, float]) -> Tensor:
        """The crop `detect` returns for this box: (3, 160, 160), values 0-255."""
        crops: Tensor = self._mtcnn.extract(
            image.convert("RGB"), np.asarray([box], dtype=np.float64), save_path=None
        )
        return crops[0] if crops.ndim == 4 else crops

    def detect(self, image: Image.Image) -> list[DetectedFace]:
        """Every face in the image that clears the probability and size thresholds.

        An image too small to hold a face of min_face_size has none, so it is not searched.
        """
        rgb = image.convert("RGB")
        if not has_search_scale(rgb.width, rgb.height, self.min_face_size):
            return []
        boxes, probabilities, points = self._mtcnn.detect(rgb, landmarks=True)
        if boxes is None:
            return []

        keep = [
            index
            for index, probability in enumerate(probabilities)
            if keeps_face(
                probability,
                boxes[index],
                min_probability=self.min_probability,
                min_face_size=self.min_face_size,
            )
        ]
        if not keep:
            return []

        crops = self._mtcnn.extract(rgb, boxes[keep], save_path=None)
        if crops is None:
            return []
        if crops.ndim == 3:
            crops = crops.unsqueeze(0)

        faces = [
            DetectedFace(
                box=(
                    float(boxes[index][0]),
                    float(boxes[index][1]),
                    float(boxes[index][2]),
                    float(boxes[index][3]),
                ),
                probability=float(probabilities[index]),
                crop=crops[position],
                landmarks=tuple((float(x), float(y)) for x, y in points[index]),
            )
            for position, index in enumerate(keep)
        ]
        return sorted(faces, key=lambda face: face.probability, reverse=True)
