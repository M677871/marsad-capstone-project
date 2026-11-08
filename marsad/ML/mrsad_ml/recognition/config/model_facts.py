"""Facts about the face model that are not settings: its vector and crop sizes, how its input
is normalised, and the file its stock weights are cached in."""

from __future__ import annotations

#: InceptionResnetV1's embedding size.
EMBEDDING_DIMENSIONS = 512
#: The face crop the embedder takes, in pixels (square).
IMAGE_SIZE = 160

#: Pixel normalisation, exactly as the network was trained (`transforms.Normalize(0.5, 0.5)`
#: over `ToTensor()`): `(x / PIXEL_SCALE - NORMALISATION_MEAN) / NORMALISATION_STD` maps
#: 0-255 to -1..1. facenet-pytorch's own standardisation divides by 128, so it is not used.
PIXEL_SCALE = 255.0
NORMALISATION_MEAN = 0.5
NORMALISATION_STD = 0.5

#: The file facenet-pytorch caches the stock VGGFace2 weights in; its SHA-256 is the
#: `model_version` of every vector the stock model produces.
VGGFACE2_WEIGHTS_FILE = "20180402-114759-vggface2.pt"
