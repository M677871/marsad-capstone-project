from __future__ import annotations

import numpy as np

from mrsad_ml.recognition.config.model_facts import IMAGE_SIZE

TEMPLATE_112 = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float64,
)


BORDER = 10.0
TEMPLATE = TEMPLATE_112 / 112.0 * (IMAGE_SIZE - 2 * BORDER) + BORDER


MTCNN_TEMPLATE = np.array(
    [
        [51.7362, 65.3315],
        [114.5704, 63.7705],
        [84.3067, 92.3576],
        [57.0485, 116.767],
        [112.8824, 115.4249],
    ],
    dtype=np.float64,
)


TEMPLATES = {"arcface": TEMPLATE, "mtcnn": MTCNN_TEMPLATE}
