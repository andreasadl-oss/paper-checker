"""Which papers are labelled by hand, and which items in each (issue #51).

Two seeded draws, both made before any label or result is seen:

- **papers** (`draw_papers`): of one sample of the corpus
  (`dtacheck.corpus.sample`), those labelled (25 of the pilot, #52), and of
  those the **full papers** (about 15%), where every item and every place is
  labelled. Written once; a second draw is refused.
- **items** (`item_order`): in any other paper, `PER_KIND` items of each kind.
  How many items a paper has is known only when the labeller has counted
  them, so the draw is an order of all numbers up to `MAX_ITEMS`, fixed per
  seed, paper and kind: the items labelled are the first `PER_KIND` numbers
  in it that the paper has (`drawn`). That is a simple random sample of any
  count, and a corrected count moves as few items as it can.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, Sequence, get_args

from dtacheck.corpus.europepmc import write_atomic

__all__ = ["FULL_SHARE", "ITEM_KINDS", "MAX_ITEMS", "PER_KIND", "ItemKind", "LabelDraw", "draw_papers", "drawn", "item_order"]

# The lists of a paper record, in the order they are counted.
ItemKind = Literal["comparisons", "summaries", "frequency_tables", "tests", "regressions"]
ITEM_KINDS: tuple[ItemKind, ...] = get_args(ItemKind)
PER_KIND = 4
FULL_SHARE = 0.15
MAX_ITEMS = 999


@dataclass(frozen=True)
class LabelDraw:
    set: str  # the sample drawn from ("pilot")
    seed: int
    papers: int  # how many papers the sample has
    labelled: list[str]  # PMCIDs, sorted
    full: list[str]  # of those, the ones labelled in full

    def save(self, path: Path) -> None:
        if path.exists():
            raise FileExistsError(f"{path} exists. The papers to label are drawn once, before labelling starts.")
        write_atomic(path, (json.dumps(asdict(self), indent=1) + "\n").encode())

    @classmethod
    def load(cls, path: Path) -> LabelDraw:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


def draw_papers(name: str, papers: Sequence[str], seed: int, labelled: int, full: int | None = None) -> LabelDraw:
    """`labelled` of the papers, and `full` of those (default: `FULL_SHARE`
    of them). The same papers and seed always give the same draw."""
    if full is None:
        full = round(FULL_SHARE * labelled)
    ids = sorted(set(papers))
    if not 0 <= full <= labelled <= len(ids):
        raise ValueError(f"cannot draw {labelled} papers, {full} of them in full, from {len(ids)}")
    chosen = random.Random(seed).sample(ids, labelled)
    return LabelDraw(set=name, seed=seed, papers=len(ids), labelled=sorted(chosen), full=sorted(chosen[:full]))


def item_order(seed: int, paper: str, kind: ItemKind) -> list[int]:
    """The numbers 1 to `MAX_ITEMS` in the order they are drawn."""
    return random.Random(f"{seed}/{paper}/{kind}").sample(range(1, MAX_ITEMS + 1), MAX_ITEMS)


def drawn(seed: int, paper: str, kind: ItemKind, count: int, full: bool) -> list[int]:
    """Which of a paper's `count` items of a kind are labelled, in order."""
    if full:
        return list(range(1, count + 1))
    return sorted([k for k in item_order(seed, paper, kind) if k <= count][:PER_KIND])
