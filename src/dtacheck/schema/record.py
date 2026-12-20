"""The paper record: the interface between any extractor and the checks
(issue #43; ADR 0002, ADR 0008; docs/paper-record.md).

A paper record is a flat list of **comparisons**: one index test against one
reference standard in one population, with optional qualifiers (cutoff,
subgroup, reader, other). Every value is a **printed** string as the paper
prints it, with a **provenance** pointer into the normalised document
(`dtacheck.adapters.jats`). Nothing is derived or parsed here: a value the
paper does not print is absent, and parsing is the checks' job.

The models are generic over the value type, so the record an extractor
returns (`Printed` values) and the record after the provenance check
(`Verified` values, with their spans; `dtacheck.schema.provenance`) share
one shape.
"""

from __future__ import annotations

from typing import Annotated, Generic, Literal, TypeVar, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

__all__ = [
    "CI_FIELDS", "COUNT_FIELDS", "METRICS", "SCHEMA_VERSION", "VALUE_FIELDS",
    "CellPointer", "Comparison", "FootnotePointer", "PaperRecord", "Pointer", "Printed",
    "Qualifier", "TextPointer",
]

SCHEMA_VERSION = 1

# Named as the checks' inputs (`dtacheck two-by-two --help`).
COUNT_FIELDS = ("n_pos", "n_neg", "n_total", "tp", "fp", "fn", "tn")
METRICS = ("sensitivity", "specificity", "ppv", "npv", "accuracy", "prevalence")
CI_FIELDS = tuple(f"{m}_ci_{side}" for m in METRICS for side in ("lower", "upper"))
VALUE_FIELDS = COUNT_FIELDS + METRICS + CI_FIELDS


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Pointers --------------------------------------------------------------------------------

class CellPointer(_Model):
    """A table cell by the adapter's slot grid: 0-based, header rows included."""
    kind: Literal["cell"] = "cell"
    table: str
    row: int = Field(ge=0)
    col: int = Field(ge=0)


class TextPointer(_Model):
    """A body paragraph. The extractor gives no offsets; the provenance check
    finds the span."""
    kind: Literal["text"] = "text"
    paragraph: str


class FootnotePointer(_Model):
    """A table footnote."""
    kind: Literal["footnote"] = "footnote"
    table: str
    footnote: str


Pointer = Annotated[Union[CellPointer, TextPointer, FootnotePointer], Field(discriminator="kind")]


# --- Values ----------------------------------------------------------------------------------

class Printed(_Model):
    """A value as printed, and where it is printed."""
    text: str = Field(min_length=1)
    source: Pointer


V = TypeVar("V", bound=Printed)


class Qualifier(_Model, Generic[V]):
    """What singles a comparison out within its index test and reference
    standard: a cutoff, a subgroup, a reader, or something else."""
    kind: Literal["cutoff", "subgroup", "reader", "other"]
    value: V


class Comparison(_Model, Generic[V]):
    """One index test against one reference standard in one population,
    under its qualifiers: the unit one set of checks runs on. A paper that
    splits by cutoff × subgroup has one comparison per cell of the split."""
    id: str = Field(min_length=1)  # unique within the record, e.g. "c1"
    index_test: V | None = None
    reference_standard: V | None = None
    qualifiers: list[Qualifier[V]] = []

    n_pos: V | None = None
    n_neg: V | None = None
    n_total: V | None = None
    tp: V | None = None
    fp: V | None = None
    fn: V | None = None
    tn: V | None = None

    sensitivity: V | None = None
    sensitivity_ci_lower: V | None = None
    sensitivity_ci_upper: V | None = None
    specificity: V | None = None
    specificity_ci_lower: V | None = None
    specificity_ci_upper: V | None = None
    ppv: V | None = None
    ppv_ci_lower: V | None = None
    ppv_ci_upper: V | None = None
    npv: V | None = None
    npv_ci_lower: V | None = None
    npv_ci_upper: V | None = None
    accuracy: V | None = None
    accuracy_ci_lower: V | None = None
    accuracy_ci_upper: V | None = None
    prevalence: V | None = None
    prevalence_ci_lower: V | None = None
    prevalence_ci_upper: V | None = None


def _unique_ids(comparisons: list[Comparison]) -> list[Comparison]:
    ids = [c.id for c in comparisons]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(f"comparison ids must be unique: {', '.join(dupes)}")
    return comparisons


class PaperRecord(_Model):
    """What an extractor returns for one paper."""
    schema_version: Literal[1] = 1  # SCHEMA_VERSION
    document: str  # the normalised document's id (Document.id)
    comparisons: list[Comparison[Printed]]

    _ids = field_validator("comparisons")(_unique_ids)
