"""Turning a detected face into the crop the embedder sees.

The platform's crop is MTCNN's box plus a margin, resized to 160x160 (`MtcnnFaceDetector.crop`),
with no rotation correction. `similarity.py` offers the alternative the literature usually
recommends: a similarity transform that puts the five landmarks on a fixed template. Which one
runs is configuration (`FaceDetectorConfig.alignment`); docs/ML_PIPELINE.md records what each
measured.
"""
