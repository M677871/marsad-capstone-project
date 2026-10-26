"""Face detection and alignment with MTCNN (plan §10).

facenet-pytorch ships MTCNN's weights inside the package, so detection works with no network
access and no separate download.

`post_process=False` is deliberate: MTCNN would otherwise apply facenet's own standardisation
`(x - 127.5) / 128`, but the checkpoint was trained with `(x/255 - 0.5) / 0.5`. The detector
therefore returns raw 0-255 crops and `FaceEmbedder.embed` (embedding/facenet.py) does the normalisation, so exactly
one convention exists in the codebase.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
from facenet_pytorch import MTCNN
from PIL import Image
from torch import Tensor

from mrsad_ml.config import IMAGE_SIZE, FaceDetectorConfig

#: Defaults calibrated by the Phase 5 aligned evaluation (docs/ML_EVALUATION.md), kept in config.
DEFAULT_MARGIN = FaceDetectorConfig.margin
DEFAULT_MIN_FACE_SIZE = FaceDetectorConfig.min_face_size
DEFAULT_MIN_PROBABILITY = FaceDetectorConfig.min_probability

#: MTCNN's five landmarks, (x, y) each: left eye, right eye, nose, left and right mouth corner.
Landmarks = tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class DetectedFace:
    """One detected face: where it is, how confident the detector was, and its aligned crop."""

    #: (x1, y1, x2, y2) in the original image's pixel coordinates.
    box: tuple[float, float, float, float]
    probability: float
    #: (3, 160, 160) float tensor, values 0-255.
    crop: Tensor
    #: The five landmarks MTCNN found with this face, in the image's coordinates.
    landmarks: Landmarks | None = None

    @property
    def width(self) -> float:
        return self.box[2] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]


class MtcnnFaceDetector:
    """Wraps MTCNN. One instance per inference worker process.

    Implements `protocols.FaceDetector`.
    """

    def __init__(
        self,
        *,
        margin: int = DEFAULT_MARGIN,
        min_face_size: int = DEFAULT_MIN_FACE_SIZE,
        min_probability: float = DEFAULT_MIN_PROBABILITY,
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
            if probability is not None
            and probability >= self.min_probability
            and _is_large_enough(boxes[index], self.min_face_size)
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
                box=(float(boxes[index][0]), float(boxes[index][1]), float(boxes[index][2]), float(boxes[index][3])),
                probability=float(probabilities[index]),
                crop=crops[position],
                landmarks=tuple((float(x), float(y)) for x, y in points[index]),
            )
            for position, index in enumerate(keep)
        ]
        return sorted(faces, key=lambda face: face.probability, reverse=True)


def _is_large_enough(box: np.ndarray, minimum: int) -> bool:
    return bool((box[2] - box[0]) >= minimum and (box[3] - box[1]) >= minimum)


def stack(faces: list[DetectedFace]) -> Tensor:
    """Batch crops into one (N, 3, 160, 160) tensor so a frame is embedded in a single pass."""
    return torch.stack([face.crop for face in faces])
