"""The fixed recognition data set: LFW identities to enroll, and strangers to stay unknown.

LFW is the only labelled face data on this machine, it is public, and it is what
ML_EVALUATION.md measured on, so the numbers here can be read next to those. It is fetched by
`evaluate_lfw_aligned.py` (scikit-learn's fetcher, no credentials) into
`~/scikit_learn_data/lfw_home/lfw_funneled`; `MRSAD_LFW_DIR` points elsewhere.

The selection is deterministic (sorted names, sorted files, a fixed stride), so two runs on two
machines see the same images in the same order:

* **people**: every identity with at least `min_images` photographs, capped at `cap` photos each
  (George W. Bush alone has 530, and would otherwise dominate every average);
* **strangers**: one photograph each of `strangers` identities that have a single photograph in
  LFW, so they can never be enrolled by accident.

No image is copied or written anywhere; the harness reads them where they are.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path


def lfw_dir() -> Path:
    configured = os.environ.get("MRSAD_LFW_DIR")
    path = (
        Path(configured)
        if configured
        else Path.home() / "scikit_learn_data" / "lfw_home" / "lfw_funneled"
    )
    if not path.is_dir():
        raise SystemExit(
            f"LFW not found at {path}. Run evaluation/evaluate_lfw_aligned.py once to download it "
            "(no credentials), or set MRSAD_LFW_DIR."
        )
    return path


@dataclass(frozen=True)
class EvalSet:
    """Every image the recognition benchmark uses, in a fixed order."""

    paths: tuple[Path, ...]
    #: The LFW identity of each image (folder name).
    identities: tuple[str, ...]
    #: True for the people who may be enrolled, False for the strangers.
    enrollable: tuple[bool, ...]

    @property
    def fingerprint(self) -> str:
        """Identifies the image list, so a cache is never read for a different selection."""
        digest = hashlib.sha256()
        for path, identity, person in zip(self.paths, self.identities, self.enrollable, strict=True):
            digest.update(f"{identity}/{path.name}/{int(person)}\n".encode())
        return digest.hexdigest()[:16]

    def __len__(self) -> int:
        return len(self.paths)


def build(
    *, min_images: int = 4, cap: int = 10, strangers: int = 1000, folders_limit: int | None = None
) -> EvalSet:
    """`folders_limit` keeps only the first N identity folders (a smoke run of the harness)."""
    root = lfw_dir()
    folders = sorted(p for p in root.iterdir() if p.is_dir())[:folders_limit]
    photos = {folder.name: sorted(folder.glob("*.jpg")) for folder in folders}

    paths: list[Path] = []
    identities: list[str] = []
    enrollable: list[bool] = []
    for name, files in photos.items():
        if len(files) >= min_images:
            for path in files[:cap]:
                paths.append(path)
                identities.append(name)
                enrollable.append(True)

    singles = [name for name, files in photos.items() if len(files) == 1]
    if strangers:
        stride = max(1, len(singles) // strangers)
        for name in singles[::stride][:strangers]:
            paths.append(photos[name][0])
            identities.append(name)
            enrollable.append(False)

    return EvalSet(tuple(paths), tuple(identities), tuple(enrollable))
