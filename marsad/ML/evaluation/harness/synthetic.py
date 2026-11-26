from __future__ import annotations

import numpy as np


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / np.linalg.norm(vector)


def _orthogonal_noise(photos: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    basis, _ = np.linalg.qr(photos.T.astype(np.float64))
    noise = rng.normal(size=photos.shape[1])
    noise -= basis @ (basis.T @ noise)
    return _unit(noise)


def lookalike(photos: np.ndarray, target: float, mode: str, rng: np.random.Generator) -> np.ndarray:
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
    out = []
    for _ in range(photos):
        noise = _orthogonal_noise(center[None, :], rng)
        out.append(_unit((1.0 - spread) * center + spread * noise))
    return np.stack(out)


def hubness(enrollment: np.ndarray, population: np.ndarray) -> np.ndarray:
    return np.einsum("spd,nd->spn", enrollment.astype(np.float64), population.astype(np.float64)).mean(axis=(1, 2))
