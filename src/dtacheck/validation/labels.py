"""The hand labels of one paper, as the labelling page exports them (issue #51).

The labels themselves are a **paper record** (ADR 0008), like an
extraction's: the items drawn and finished, numbered as the labeller
counted them ("c3": the third comparison). Beside it: the counts, every
change of one after it was locked, which items were drawn, what the labeller
is not sure of, and the unfinished items (`drafts`, as the page keeps them).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from dtacheck.schema.record import PaperRecord, _Model
from dtacheck.validation.draw import ITEM_KINDS, ItemKind, LabelDraw, drawn

__all__ = ["PREFIX", "CountChange", "Labels", "NotSure", "load_labels"]

# An item's id is its kind's letter and its number, as in an extraction.
PREFIX: dict[ItemKind, str] = {"comparisons": "c", "summaries": "s", "frequency_tables": "f", "tests": "h", "regressions": "b"}


class CountChange(_Model):
    kind: ItemKind
    old: int
    new: int
    reason: str
    at: str


class NotSure(_Model):
    """A value the labeller could not decide (`field`: its name in the
    record, "groups[0].n" in a frequency table, a qualifier's kind; None: the
    whole item), and why."""
    item: str
    field: str | None
    note: str


class Labels(_Model):
    format: Literal[1]
    seed: int  # the draw's
    full: bool
    saved_at: str
    counts: dict[ItemKind, int]
    count_changes: list[CountChange] = []
    drawn: dict[ItemKind, list[int]]
    record: PaperRecord
    not_sure: list[NotSure] = []
    drafts: list[dict[str, object]] = Field(default=[])

    @model_validator(mode="after")
    def _drawn_as_fixed(self) -> Labels:
        if set(self.counts) != set(ITEM_KINDS):
            raise ValueError("every kind of item needs a count")
        for kind in ITEM_KINDS:
            if self.drawn.get(kind) != drawn(self.seed, self.record.document, kind, self.counts[kind], self.full):
                raise ValueError(f"the {kind} drawn are not those of the seed and the count")
        if stray := {i.id for kind in ITEM_KINDS for i in getattr(self.record, kind)} - self.ids:
            raise ValueError(f"not drawn: {', '.join(sorted(stray))}")
        return self

    @property
    def ids(self) -> set[str]:
        """The ids of the items drawn."""
        return {f"{PREFIX[kind]}{k}" for kind in ITEM_KINDS for k in self.drawn[kind]}

    @property
    def unfinished(self) -> list[str]:
        """The items drawn but not finished."""
        return sorted(self.ids - {i.id for kind in ITEM_KINDS for i in getattr(self.record, kind)})


def load_labels(path: Path, draw: LabelDraw | None = None) -> Labels:
    """The labels in an exported file; with a draw, only of a paper it drew
    and labelled as drawn."""
    labels = Labels.model_validate_json(path.read_text(encoding="utf-8"))
    if draw is not None:
        paper = labels.record.document
        if paper not in draw.labelled:
            raise ValueError(f"{path.name}: {paper} is not among the papers drawn")
        if labels.seed != draw.seed or labels.full != (paper in draw.full):
            raise ValueError(f"{path.name}: made from another draw")
    return labels
