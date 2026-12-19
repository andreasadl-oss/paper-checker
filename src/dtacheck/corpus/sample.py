"""Seeded random samples from the frame: held-out, pilot and full (ADR 0004, 0007).

One permutation of the frame's sorted ids is drawn from the seed, and the
sets are consecutive slices of it, **held-out first**: the held-out set
depends only on the seed, the frame and its own size, so growing the
pilot or the full sample later never moves a paper into or out of it.
The sets are disjoint by construction. The held-out set is for pipeline
validation only and is never used in development (ADR 0007).

The seed and the lists of ids are written under `data/private/`.
"""

from __future__ import annotations

import json
import random
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path

from dtacheck.corpus.europepmc import Frame, write_atomic

__all__ = ["SET_ORDER", "Samples", "draw_samples", "new_seed"]

SET_ORDER = ("held_out", "pilot", "full")  # slice order: earlier sets never move


def new_seed() -> int:
    return secrets.randbits(63)


@dataclass
class Samples:
    seed: int
    frame_digest: str  # Frame.digest() of the frame drawn from
    frame_size: int
    sizes: dict[str, int]
    sets: dict[str, list[str]]  # set name -> PMCIDs, in drawn order

    def save(self, path: Path, overwrite: bool = False) -> None:
        if path.exists() and not overwrite:
            raise FileExistsError(
                f"{path} exists. A sample, the held-out set above all, is drawn once; "
                "pass overwrite=True (--force) only if you mean to replace it."
            )
        write_atomic(path, json.dumps(asdict(self), indent=1).encode())

    @classmethod
    def load(cls, path: Path) -> Samples:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


def draw_samples(frame: Frame, seed: int, *, held_out: int, pilot: int, full: int) -> Samples:
    """Disjoint seeded samples of the given sizes. The same frame and seed
    always give the same sets."""
    sizes = {"held_out": held_out, "pilot": pilot, "full": full}
    for name, size in sizes.items():
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError(f"{name} must be a whole number of papers, got {size!r}")
    ids = sorted(set(frame.ids))
    if sum(sizes.values()) > len(ids):
        raise ValueError(f"the samples need {sum(sizes.values())} papers, but the frame has {len(ids)}")
    order = random.Random(seed).sample(ids, len(ids))
    sets, start = {}, 0
    for name in SET_ORDER:
        sets[name] = order[start:start + sizes[name]]
        start += sizes[name]
    return Samples(seed=seed, frame_digest=frame.digest(), frame_size=len(ids), sizes=sizes, sets=sets)
