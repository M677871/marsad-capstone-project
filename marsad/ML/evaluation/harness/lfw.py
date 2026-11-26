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
    identities: tuple[str, ...]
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
