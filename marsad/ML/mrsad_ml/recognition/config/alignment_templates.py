"""Where the five landmarks should land in an aligned 160x160 crop (left eye, right eye, nose tip,
left and right mouth corner), for five-point alignment (an option, off; ML_PIPELINE.md, R-ALIGN).

* `TEMPLATE` — the standard layout for a tight 112x112 face crop (the ArcFace reference), scaled
  into a 160x160 crop with a 10-pixel border;
* `MTCNN_TEMPLATE` — where MTCNN's own landmarks sit, on average, in the platform's box crop
  (`ML/evaluation/derive_alignment_template.py`, from LFW photographs the benchmark never uses).
  Aligning to it keeps the framing the VGGFace2 model was trained on and removes only the tilt,
  scale and offset that vary from face to face.
"""

from __future__ import annotations

import numpy as np

from mrsad_ml.recognition.config.model_facts import IMAGE_SIZE

#: The five-point template for a 112x112 tight crop (x, y): left eye, right eye, nose tip,
#: left mouth corner, right mouth corner.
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


#: The same layout in a 160x160 crop with a 10-pixel border.
BORDER = 10.0
TEMPLATE = TEMPLATE_112 / 112.0 * (IMAGE_SIZE - 2 * BORDER) + BORDER


#: The mean position of MTCNN's landmarks in the platform's 160x160 box crop (margin 20), from
#: 893 single-face LFW photographs outside the benchmark set (evaluation/
#: derive_alignment_template.py, 2026-10-14; per-point spread 4-19 px). The face is larger here
#: than in `TEMPLATE`: 63 px between the eyes, against 44.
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


#: Template name -> the layout. Each has its own tag, so its vectors get their own model_version.
TEMPLATES = {"arcface": TEMPLATE, "mtcnn": MTCNN_TEMPLATE}
