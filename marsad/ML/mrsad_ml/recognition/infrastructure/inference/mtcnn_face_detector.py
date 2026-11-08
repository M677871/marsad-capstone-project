"""Face detection and alignment with MTCNN (plan §10).

facenet-pytorch ships MTCNN's weights inside the package, so detection works with no network
access and no separate download.

`post_process=False` is deliberate: MTCNN would otherwise apply facenet's own standardisation
`(x - 127.5) / 128`, but the checkpoint was trained with `(x/255 - 0.5) / 0.5`. The detector
therefore returns raw 0-255 crops and `FaceEmbedder.embed` (facenet_embedder.py) does the
normalisation, so exactly one convention exists in the codebase.
"""

from __future__ import annotations

import numpy as np
import torch
from facenet_pytorch import MTCNN
from PIL import Image
from torch import Tensor

from mrsad_ml.recognition.config.face_detector_config import FaceDetectorConfig
from mrsad_ml.recognition.config.model_facts import IMAGE_SIZE
from mrsad_ml.recognition.domain.detected_face import DetectedFace
from mrsad_ml.recognition.rules.face_filter import keeps_face


class MtcnnFaceDetector:
    """Wraps MTCNN. One instance per inference worker process.

    Implements `contracts.FaceDetector`.
    """

    def __init__(
        self,
        *,
        # The calibrated defaults (Phase 5, docs/ML_EVALUATION.md) live in config.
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
        """The crop `detect` returns for this box: (3, 160, 160), values 0-255.

        MTCNN reports boxes as Python floats; float64 keeps them exact, so the crop is identical.
        """
        crops: Tensor = self._mtcnn.extract(
            image.convert("RGB"), np.asarray([box], dtype=np.float64), save_path=None
        )
        return crops[0] if crops.ndim == 4 else crops

    def detect(self, image: Image.Image) -> list[DetectedFace]:
        """Every face in the image that clears the probability and size thresholds.

        Ordered by detector confidence, highest first.
        """
        rgb = image.convert("RGB")
        # The landmarks come from the same pass (MTCNN's last stage computes them anyway).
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
        if crops.ndim == 3:  # a single face comes back unbatched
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
