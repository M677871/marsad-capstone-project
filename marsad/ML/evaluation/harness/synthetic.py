"""Synthetic face vectors for the two failure cases no photo set on this machine contains.

* **Look-alikes** (`lookalike`): a query vector whose cosine similarity to an enrolled student is
  set exactly. Two kinds: one that resembles **one** of the student's photos (`one_photo`: the
  similarity to that photo is the target, to the others proportionally less), and one that
  resembles **the person** (`person`: close to the mean of their photos, so every photo scores
  about the same). The rest of the vector is random and orthogonal to the student's photos, so it
  resembles nobody else in particular.
* **Hubs** (`hub_enrollment`): an enrollment whose photos all lie near the average face of the
  population. A generic, low-information enrollment (a blurred, dark or tiny capture tends to land
  there) resembles a little of everybody, which is what "hubness" measures.

These are vectors, not faces: they test the decision rule's arithmetic at exactly the scores that
matter, not the network.
"""

from __future__ import annotations

import numpy as np


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / np.linalg.norm(vector)


def _orthogonal_noise(photos: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A random unit vector orthogonal to every one of `photos` (rows)."""
    basis, _ = np.linalg.qr(photos.T.astype(np.float64))
    noise = rng.normal(size=photos.shape[1])
    noise -= basis @ (basis.T @ noise)
    return _unit(noise)


def lookalike(photos: np.ndarray, target: float, mode: str, rng: np.random.Generator) -> np.ndarray:
    """A unit query vector whose best photo similarity to this student (`max`, the platform's
    score) is exactly `target`."""
    photos = photos.astype(np.float64)
    if mode == "one_photo":
        anchor = photos[0]
        scale = 1.0
    elif mode == "person":
        anchor = _unit(photos.mean(axis=0))
        scale = float(np.max(photos @ anchor))
    else:
        raise ValueError(f"unknown look-alike mode {mode!r}")
    c = min(target / scale, 1.0)
    query = c * anchor + np.sqrt(max(0.0, 1.0 - c * c)) * _orthogonal_noise(photos, rng)
    return _unit(query)


def mean_face(vectors: np.ndarray) -> np.ndarray:
    """The population's average face direction (unit vector)."""
    return _unit(vectors.astype(np.float64).mean(axis=0))


def hub_enrollment(center: np.ndarray, photos: int, spread: float, rng: np.random.Generator) -> np.ndarray:
    """`photos` unit vectors around `center`, each `spread` of the way to a random direction: a
    generic enrollment whose photos agree with each other (they pass the consistency check)."""
    out = []
    for _ in range(photos):
        noise = _orthogonal_noise(center[None, :], rng)
        out.append(_unit((1.0 - spread) * center + spread * noise))
    return np.stack(out)


def hubness(enrollment: np.ndarray, population: np.ndarray) -> np.ndarray:
    """Per student (rows of `enrollment`, (students, photos, 512)): the mean cosine similarity of
    their photos to every vector in `population` (other people's photos)."""
    return np.einsum("spd,nd->spn", enrollment.astype(np.float64), population.astype(np.float64)).mean(axis=(1, 2))
