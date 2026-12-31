"""The abstract beside the body (issue #56, decided 2026-12-23).

The checks use the body's value; the abstract's only where the body prints
none. So a value printed in both counts once, and an abstract that differs
from the body never makes a variant group. `body_first` leaves out of a
verified record what the body replaces:

- a field (or qualifier) with a place in the body loses those in the
  abstract, its stated scales in the abstract with them;
- a **count** in the abstract is also left out where the body prints any
  other count of the same item. An abstract often gives the number enrolled:
  75 there beside 30 + 40 analysed in a table is no error, but would be
  flagged as one;
- the places that quote words for a rule or a test (`WORD_FIELDS`: `limits`,
  `paired`, `ci_method`, ...) are no values: all are kept. Sidedness is read as a value (two
  places that differ make variants), so there the body's goes first too.

`compare` counts, apart from every result, the values printed in both:
whether each agrees with the body (read.py, `agree`: "87%" and "86.7%" do).
"Abstract and body disagree" is never a tier or a flag, and the first
assumption is an extraction error, as for `occurrence_agreement`.
"""

from __future__ import annotations

from dataclasses import dataclass

from dtacheck.errors import InputError
from dtacheck.pipeline.occurrences import field_kind, scale_beside, stated_percent, where
from dtacheck.pipeline.read import Verdict, agree, read, scale_contradicted
from dtacheck.schema.provenance import Verified, VerifiedRecord
from dtacheck.schema.record import WORD_FIELDS, HypothesisTest, Item

__all__ = ["AbstractAgreement", "AbstractDisagreement", "body_first", "compare"]


def _is_count(field: str) -> bool:
    return field.startswith("counts[") or field_kind(field) == "count"


def _values(c: Item) -> dict[str, list[Verified]]:
    """The item's value fields with an occurrence (names aside)."""
    return {f: occ for f, occ in c.values().items() if f in c.KINDS or f.startswith("counts[")}


def _body_first(c: Item) -> Item:
    values = _values(c)
    counted = any(_is_count(f) and not o.abstract for f, occ in values.items() for o in occ)

    def kept(occ: list[Verified], drop: bool = False) -> list[Verified]:
        body = [o for o in occ if not o.abstract]
        return body if body or drop else occ

    def of(field: str, occ: list[Verified]) -> list[Verified]:
        return kept(occ, counted and field in values and _is_count(field))

    changed: dict[str, object] = {}
    for f in c.OCCURRENCE_FIELDS:
        if f in WORD_FIELDS:
            continue
        occ = getattr(c, f)
        if f.endswith("_scale"):
            printed = getattr(c, f.removesuffix("_scale"))
            # The scales go with the value used: the abstract's stay with the
            # abstract's value, whatever the body says of its own.
            changed[f] = kept(occ, drop=True) if any(not o.abstract for o in printed) else occ
        else:
            changed[f] = of(f, occ)
    if isinstance(c, HypothesisTest):
        changed["counts"] = [[of(f"counts[{i}][{j}]", cell) for j, cell in enumerate(row)]
                             for i, row in enumerate(c.counts)]
    changed["qualifiers"] = [q.model_copy(update={"value": kept(q.value)}) for q in c.qualifiers]
    return c.model_copy(update=changed)


def body_first(record: VerifiedRecord) -> VerifiedRecord:
    """The record without the abstract's values that the body replaces."""
    lists = ("comparisons", "summaries", "tests", "regressions", "frequencies")
    return record.model_copy(update={name: [_body_first(c) for c in getattr(record, name)] for name in lists})


@dataclass(frozen=True)
class AbstractDisagreement:
    """A value whose print in the abstract fits none in the body."""

    item: str
    field: str
    body: tuple[Verified, ...]
    abstract: tuple[Verified, ...]

    def to_json(self) -> dict[str, object]:
        def places(occurrences: tuple[Verified, ...]) -> list[dict[str, str]]:
            return [{"text": o.text, "place": where(o.source)} for o in occurrences]

        return {"item": self.item, "field": self.field, "body": places(self.body), "abstract": places(self.abstract)}


@dataclass(frozen=True)
class AbstractAgreement:
    """One paper's values printed in both the abstract and the body."""

    both: int
    agree: int
    undecidable: int
    disagreements: tuple[AbstractDisagreement, ...]

    def counts(self) -> dict[str, int]:
        return {"both": self.both, "agree": self.agree, "disagree": len(self.disagreements),
                "undecidable": self.undecidable}

    def to_json(self) -> dict[str, object]:
        return {**self.counts(), "disagreements": [d.to_json() for d in self.disagreements]}


def _verdict(c: Item, field: str, occurrences: list[Verified]) -> Verdict:
    """Whether each of the abstract's prints agrees with one of the body's
    (which may differ among themselves). One that cannot be read, or
    whose scale is an input error, is undecidable."""
    kind = field_kind(field)
    try:
        values = [read(o.text, kind) for o in occurrences]
    except InputError:
        return "undecidable"
    stated = stated_percent(c, field) if kind == "proportion" else [False] * len(values)
    if kind == "proportion" and (scale_contradicted(values, stated) or scale_beside(c, field)):
        return "undecidable"
    body = [k for k, o in enumerate(occurrences) if not o.abstract]
    verdicts = [{agree([values[k], values[b]], kind, [stated[k], stated[b]]) for b in body}
                for k, o in enumerate(occurrences) if o.abstract]
    if all("agree" in v for v in verdicts):
        return "agree"
    return "disagree" if any(v == {"disagree"} for v in verdicts) else "undecidable"


def compare(record: VerifiedRecord) -> AbstractAgreement:
    """The values a verified record prints in both the abstract and the body."""
    verdicts: list[Verdict] = []
    disagreements: list[AbstractDisagreement] = []
    for c in record.groups:
        for field, occ in _values(c).items():
            if len({o.abstract for o in occ}) < 2:
                continue
            verdicts.append(verdict := _verdict(c, field, occ))
            if verdict == "disagree":
                disagreements.append(AbstractDisagreement(
                    c.id, field, tuple(o for o in occ if not o.abstract), tuple(o for o in occ if o.abstract)))
    return AbstractAgreement(len(verdicts), verdicts.count("agree"), verdicts.count("undecidable"), tuple(disagreements))
