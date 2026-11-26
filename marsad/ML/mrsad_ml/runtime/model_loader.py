from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING

from mrsad_ml.core.errors.ml_errors import ModelUnavailableError
from mrsad_ml.proctoring.config.object_detector_config import ObjectDetectorConfig
from mrsad_ml.recognition.config.batch_layout_config import BatchLayoutConfig
from mrsad_ml.recognition.config.embedder_config import EmbedderConfig
from mrsad_ml.recognition.config.face_detector_config import FaceDetectorConfig

if TYPE_CHECKING:
    from mrsad_ml.proctoring.infrastructure.inference.yolo_object_detector import YoloObjectDetector
    from mrsad_ml.proctoring.pipelines.proctoring_pipeline import ProctoringPipeline
    from mrsad_ml.recognition.contracts.embedder import Embedder
    from mrsad_ml.recognition.infrastructure.inference.facenet_embedder import FaceEmbedder
    from mrsad_ml.recognition.infrastructure.inference.mtcnn_face_detector import MtcnnFaceDetector
    from mrsad_ml.recognition.pipelines.recognition_pipeline import RecognitionPipeline


logger = logging.getLogger("mrsad_ml")


class ModelLoader:
    def __init__(
        self,
        *,
        face_detector: FaceDetectorConfig | None = None,
        embedder: EmbedderConfig | None = None,
        object_detector: ObjectDetectorConfig | None = None,
        batch_layout: BatchLayoutConfig | None = None,
    ) -> None:
        self.face_detector_config = face_detector or FaceDetectorConfig()
        self.embedder_config = embedder or EmbedderConfig()
        self.object_detector_config = object_detector or ObjectDetectorConfig()
        self.batch_layout_config = batch_layout or BatchLayoutConfig()
        self._face_detector: MtcnnFaceDetector | None = None
        self._embedder: FaceEmbedder | None = None
        self._object_detector: YoloObjectDetector | None = None
        self._recognition: RecognitionPipeline | None = None
        self._proctoring: ProctoringPipeline | None = None

    def embedder(self) -> FaceEmbedder:
        if self._embedder is None:
            from mrsad_ml.recognition.infrastructure.inference.facenet_embedder import FaceEmbedder

            config = self.embedder_config
            started = time.monotonic()
            if config.source == "vggface2":
                embedder = FaceEmbedder.stock_vggface2(torch_threads=config.torch_threads)
            else:
                if not config.checkpoint_path:
                    raise ModelUnavailableError("FACE_CHECKPOINT_PATH is not set")
                embedder = FaceEmbedder.from_checkpoint(
                    Path(config.checkpoint_path), torch_threads=config.torch_threads
                )
            logger.info(
                "face embedder loaded: %s, model_version %s, in %.1f s",
                embedder.info.source,
                embedder.info.model_version[:16],
                time.monotonic() - started,
            )
            self._embedder = embedder
        return self._embedder

    def face_detector(self) -> MtcnnFaceDetector:
        if self._face_detector is None:
            from mrsad_ml.recognition.infrastructure.inference.mtcnn_face_detector import (
                MtcnnFaceDetector,
            )

            self._face_detector = MtcnnFaceDetector.from_config(self.face_detector_config)
            logger.info("face detector loaded: MTCNN %s", self.face_detector_config)
        return self._face_detector

    def object_detector(self) -> YoloObjectDetector:
        if self._object_detector is None:
            from mrsad_ml.proctoring.infrastructure.inference.yolo_object_detector import (
                YoloObjectDetector,
            )

            started = time.monotonic()
            self._object_detector = YoloObjectDetector.from_config(self.object_detector_config)
            logger.info(
                "object detector loaded: YOLO %s in %.1f s",
                self.object_detector_config.weights,
                time.monotonic() - started,
            )
        return self._object_detector

    def recognition(self) -> RecognitionPipeline:
        if self._recognition is None:
            from mrsad_ml.recognition.pipelines.recognition_pipeline import RecognitionPipeline

            embedder: Embedder = self.embedder()
            if self.batch_layout_config.multi_face_channels_last:
                from mrsad_ml.recognition.infrastructure.inference import (
                    multi_face_layout_embedder,
                )

                embedder = multi_face_layout_embedder.MultiFaceLayoutEmbedder(embedder)
            self._recognition = RecognitionPipeline(self.face_detector(), embedder)
        return self._recognition

    def proctoring(self) -> ProctoringPipeline:
        if self._proctoring is None:
            from mrsad_ml.proctoring.pipelines.proctoring_pipeline import ProctoringPipeline

            self._proctoring = ProctoringPipeline(self.recognition(), self.object_detector())
        return self._proctoring
