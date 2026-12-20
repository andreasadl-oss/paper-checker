"""Agreement between the occurrences of a value: an experimental diagnostic
(issue #63, decided with the user 2026-12-20).

A paper record lists every place a value is printed (docs/paper-record.md).
For each item (GLOSSARY.md: a comparison, summary, test or regression
row) and value field printed two or more times, this reads
each occurrence as the mapper does (`read`, by the field's kind) and asks
whether they `agree` (read.py: rounding intervals that overlap, each on
its decided scale: its sign, a stated percent (#66), else the guess). An
occurrence that cannot be read as its field's kind makes the field
undecidable, like a scale that cannot be decided.

It serves two purposes that a disagreement alone cannot tell apart: a
signal of extraction errors (one occurrence put into the wrong field or
item), and a look at a paper's internal consistency (a table and
its text that disagree). **The first assumption on a disagreement is that
the extraction is wrong**; only after a person has checked it can it count
as an inconsistency in the paper.

It is kept apart from the results: never a tier, a flag or a check note
(ADR 0003, ADR 0013), and it counts towards no prevalence. The checks stay
safe without it: the mapper's variant rule runs every value that differs.
"""

from __future__ import annotations

from dataclasses import dataclass

from dtacheck.errors import InputError
from dtacheck.pipeline.mapper import field_kind, stated_percent, where
from dtacheck.pipeline.read import Verdict, agree, read
from dtacheck.schema.provenance import Verified, VerifiedRecord
from dtacheck.schema.record import (
    REGRESSION_VALUE_FIELDS,
    SUMMARY_VALUE_FIELDS,
    TEST_VALUE_FIELDS,
    VALUE_FIELDS,
    Comparison,
    HypothesisTest,
    RegressionRow,
    Summary,
)

__all__ = ["Diagnostic", "Disagreement", "diagnose"]


@dataclass(frozen=True)
class Disagreement:
    """A field whose occurrences disagree: the item's id, the field, and
    every occurrence (printed text and place)."""

    item: str
    field: str
    occurrences: tuple[Verified, ...]

    def to_json(self) -> dict[str, object]:
        return {"item": self.item, "field": self.field,
                "occurrences": [{"text": o.text, "place": where(o.source)} for o in self.occurrences]}


@dataclass(frozen=True)
class Diagnostic:
    """One paper's agreement counts: fields printed two or more times
    (`several`), of those how many agree, disagree or are undecidable, and
    each disagreement."""

    several: int
    agree: int
    disagree: int
    undecidable: int
    disagreements: tuple[Disagreement, ...]

    def counts(self) -> dict[str, int]:
        return {"several": self.several, "agree": self.agree, "disagree": self.disagree,
                "undecidable": self.undecidable}

    def to_json(self) -> dict[str, object]:
        return {"experimental": True, **self.counts(),
                "disagreements": [d.to_json() for d in self.disagreements]}


def _verdict(c: Comparison[Verified] | Summary[Verified] | HypothesisTest[Verified] | RegressionRow[Verified],
             field: str, occurrences: list[Verified]) -> Verdict:
    kind = field_kind(field)
    try:
        values = [read(o.text, kind) for o in occurrences]
    except InputError:
        return "undecidable"
    # Only a proportion field has a stated scale (as in the mapper); a test's
    # counts cell (`counts[i][j]`) is no attribute to look one up on.
    return agree(values, kind, stated_percent(c, field) if kind == "proportion" else None)


def diagnose(record: VerifiedRecord) -> Diagnostic:
    """The agreement counts for one verified paper record: its comparisons'
    value fields, then its summaries' (#67), then its tests' (#68: the
    statistic, df, p, sidedness and each count), then its regression
    rows' (#69: the CI limits too)."""
    verdicts: list[Verdict] = []
    disagreements: list[Disagreement] = []
    for c in record.groups:
        for field, occurrences in c.values().items():
            value = (field in VALUE_FIELDS + SUMMARY_VALUE_FIELDS + TEST_VALUE_FIELDS + REGRESSION_VALUE_FIELDS
                     or field.startswith("counts["))
            if not value or len(occurrences) < 2:
                continue
            verdict = _verdict(c, field, occurrences)
            verdicts.append(verdict)
            if verdict == "disagree":
                disagreements.append(Disagreement(c.id, field, tuple(occurrences)))
    return Diagnostic(len(verdicts), verdicts.count("agree"), verdicts.count("disagree"),
                      verdicts.count("undecidable"), tuple(disagreements))
