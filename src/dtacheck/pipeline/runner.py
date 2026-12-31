"""The pipeline runner and the corpus summary (issue #46).

For each paper record (JSON) in a directory, with its JATS document named
`<document>.xml` (the corpus download's naming) in another: verify (#43),
map, run each call, and write the paper's results as JSON in the schema of
`dtacheck run --json`, with these fields added (new fields need no schema
bump):

- per result: `item` (the id of its item, GLOSSARY.md: a comparison,
  summary, test, regression row or frequency row; for cutoff-table the ids
  of its comparisons, joined by " + "),
  `declaration_source` (ADR 0015; `none`, or `rule`: grim-percentage,
  sd-or-se, grim, grimmer, and where something was derived summary-order,
  two-by-two, sens-spec-ci, chi-squared, f-to-p, z-or-q, statistic-to-p,
  independent-t, paired-t, one-way-anova and regression),
  `declaration` for a check a rule declares: the `rule` and the `places` of
  each fact it rests on (rules.py; several rules joined by " + ", no place: a
  default, ADR 0020), `not_declared` (each rule that did not hold for a check
  that runs without it, with its `blocker`), `sources` (each record field
  used -> the places its occurrences came from, a stated scale as
  `<field>_scale`) and `scales` (each proportion field -> where its
  scale came from: sign, stated or guess; #66);
- per paper: `cells_without_pair` (#49: the cells of a frequency table that
  print no count with a percentage, so gave no frequency row), `flagged_items` (the ids of the items with at least one flag,
  once each; Counting flags, below), `extraction_failures` (each occurrence dropped by the
  provenance check), `not_mapped` (each extracted unit no result was made
  for, and why; a `not-declared` one with the `rule` that did not hold and
  the `blocker`), `scale_not_covering` (each verified stated scale that
  covers none of its field's values, so was not applied; #66), `input_errors` (calls the check refused) and
  `occurrence_agreement` (experimental, #63; `agreement.py`): the fields
  printed two or more times, how many agree, disagree or are
  undecidable, and each disagreement with its occurrences. Never a tier,
  flag or note (ADR 0003, 0013); the first assumption on a disagreement
  is an extraction error;
- also per paper `abstract_and_body` (#56; `abstract.py`): the values printed in
  both the abstract and the body, how many agree, disagree or are
  undecidable, and each disagreement. The body's value is the one used;
  a disagreement is no flag either, and makes no variant group.

**Variant groups** (mapper.py; decided 2026-12-20). Every variant of a
group is run. If every variant gives a result and all give the same tier,
the group gives one result with that tier: the variant from a table cell
if there is one, else the first. The result then carries
`occurrences_differ`: the field, which variant is reported and why, and
every variant's result (value, places, tier, notes, ...). This marker is
pipeline metadata, not a check note (ADR 0013). Otherwise (tiers differ,
or a variant is an input error, the mapper's or the check's) the group
gives no result: it is listed in `not_mapped` as `depends-on-occurrence`,
every variant kept, and is never a flag nor counted in a tier.

Then a **corpus summary**, per check and stage, each counted as papers,
comparisons and calls (a unit is one potential call: a comparison for
two-by-two, a comparison's CI for one metric for sens-spec-ci); for
summary-order, sd-range, sd-or-se, grim and grimmer, papers, summaries (Table 1 rows, #67) and
calls; for the test-statistic checks (#68), papers, tests and calls (a
test's Z and Q are two z-or-q calls, its t and chi2 two statistic-to-p
calls); for regression (#69), papers, regressions (regression rows) and
calls; for grim-percentage (#49), papers, frequencies (frequency rows) and
calls; for cutoff-table (#49), papers, cutoff_sets (comparisons that differ
only in their cutoff) and calls (each set one):

    present        from the inventory (#47), if one is given: papers whose
                   inventory finds the check's inputs printed (table or
                   text), with the statement its rule needs, if any; papers
                   only, the inventory has no comparisons; null without one
    extracted_not_present
                   units extracted in a paper where they are not `present`:
                   the inventory's own misses. Units that lack an input or
                   a declaration are left out, since the inventory asks for
                   all a check needs. Null without an inventory
    extracted      units with a value that passed the provenance check
    not_mapped     per reason the check can have: input-error, occurrences-differ,
                   missing-group-size (two-by-two, sens-spec-ci), missing-input
                   (sd-range, sd-or-se, grim, grimmer, the test checks),
                   not-declared (grim-percentage, sd-or-se, grim, grimmer: the rule did not hold;
                   independent-t, paired-t, one-way-anova: log values; cutoff-table: averages); and
                   same-cutoff (cutoff-table);
                   depends-on-occurrence
    variant_groups groups whose variants agree (counted in mapped too) and
                   groups that depend on the occurrence
    mapped         units that became a call (a variant group whose variants agree
                   counts once)
    input_errors   calls the check refused as an input error
    results        calls that gave a result (any tier)
    checked        results other than NOT_CHECKABLE (something was tested)
    tiers          results per tier, every tier listed
    notes          results per note code. For a p that is not tested, these say
                   what it fits: `fits-no-computed-test` counts those that no
                   method gives, apart from the flags (ADR 0021)
    flags          tier-1 results only (GLOSSARY: result vs flag)
    rules, not_declared_by
                   only for a check a rule declares (ADR 0015): the results
                   per rule (a result can rest on several), and per blocker
                   the units not declared, or for a check that runs
                   undeclared too the results a rule did not hold for
    method_named   only for sens-spec-ci: the papers that name the method of
                   a CI of sensitivity or specificity, per method (`other`:
                   not computed here), and those whose words are not
                   recognised (ADR 0020)
    test_named     only for chi-squared: the papers and tests whose test is
                   named, per test, those not recognised, and the tests with a
                   p and no chi-squared statistic (`p_alone`), named or not
    cells_without_pair
                   only for grim-percentage: the papers and cells of its
                   frequency tables that print no count with a percentage
                   ("-", "12.3 (4.5)"), so are no unit
    mean_could_fail
                   only for grim: the summaries whose mean GRIM could fail at
                   its printed decimals and n (ADR 0012), whether or not whole
                   numbers are stated; the group's stated n serves, items = 1.
                   A count for the pilot, no result
    scale          values: the proportion values of every call made (every
                   variant included) by where their scale came from (#66):
                   sign, stated, guess; input_errors: units (or variants)
                   not mapped for an input error about the scale;
                   scale-not-covering: stated scales of a field the check
                   takes that cover none of its values, so were not applied
                   (papers, comparisons, occurrences); never an extraction
                   failure. Only for the checks on comparisons and
                   frequency rows (counted by frequency table): the others have no proportion field

**Which papers** (#47, decided 2026-12-23). With inventories, every count
from the records is over the same papers, so present, extracted, checked and
the tiers share one denominator: those with both a paper record that was read
and a usable inventory (`papers.counted`). A paper that misses either is in
`left_out`, with the reason: `no-usable-record` (none, or in `not_read`),
`no-inventory`, or `unusable-inventory` (the LLM's answer failed the schema).
Its own result file is still written. The `inventory` section counts every
inventory given.

**Counting flags** (#49, #68; decided 2026-12-23). Each check counts its own
flags (above). The headline, `flags`, counts over all checks the `papers`
with at least one flag, once each, and the `items` with at least one flag,
once each. Flags are not added up over checks: one wrong p beside a t is
flagged by independent-t and by statistic-to-p, but is one mistake in one
test. A cutoff set counts as one item more only if its rows cannot be
ordered. Each row of it that fits no 2x2 table by itself counts as its
comparison, once, whether or not `two-by-two` flagged that too (decided 2026-12-31).

Also the inventory's own counts (`inventory`, see inventory.py; null
without one), the extraction failures, overall and per check (occurrences in the
fields the check takes), and `occurrence_agreement` (experimental): the
agreement counts over the corpus and per paper; `abstract_and_body` the same
for the values printed in both the abstract and the body.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable

from pydantic import ValidationError

from dtacheck.adapters.jats import Document, parse_jats
from dtacheck.checks.cutoff_table import CutoffTableResult
from dtacheck.cli import Outcome, evaluate, results_document
from dtacheck.errors import InputError
from dtacheck.pipeline.abstract import AbstractAgreement, body_first, compare
from dtacheck.pipeline.agreement import Diagnostic, diagnose
from dtacheck.pipeline.export import entries
from dtacheck.pipeline.inventory import Inventory
from dtacheck.pipeline.inventory import load as load_inventories
from dtacheck.pipeline.inventory import summarise as summarise_inventories
from dtacheck.pipeline.interval_rules import quoted_methods
from dtacheck.pipeline.mapper import (
    CHECKS,
    CI_METRICS,
    DECLARATION_SOURCE,
    SCALE_SOURCES,
    Call,
    Mapped,
    Unmapped,
    VariantGroup,
    map_record,
    where,
)
from dtacheck.pipeline.named_test import quoted_test
from dtacheck.pipeline.summary_rules import mean_could_fail
from dtacheck.pipeline.words import Paper
from dtacheck.result import Tier
from dtacheck.schema.provenance import REASONS, VerifiedRecord, verify
from dtacheck.schema.record import CI_FIELDS, PaperRecord

__all__ = ["DEFAULT_OUT", "PaperRun", "run_corpus", "run_paper", "summarise"]

DEFAULT_OUT = Path("data/private/pipeline/results")  # git-ignored (ADR 0010, 0011)
SUMMARY_VERSION = 1

_TWO_BY_TWO_FIELDS = (
    "n_pos", "n_neg", "n_total", "sensitivity", "specificity", "ppv", "npv", "accuracy", "prevalence",
    "tp", "fp", "fn", "tn",
)
# The record fields each check takes, for its extraction-failure count
# (a test's cells of counts by their prefix, `counts[`), among the fields
# of the list its unit lives in (`_LEVEL`): the summaries a test compares
# count for summary-order and sd-range, not for the test, and a regression
# row's p for regression, not for the test checks.
_FIELDS = {
    "two-by-two": set(_TWO_BY_TWO_FIELDS)
    | {"ppv_npv_source", "ppv_npv_prevalence", "readers_folds", "combined", "accuracy_definition"},
    "sens-spec-ci": set(_TWO_BY_TWO_FIELDS) | {f for f in CI_FIELDS if f.split("_ci_")[0] in ("sensitivity", "specificity")}
    | {"ci_method", "ci_level", "analysis_unit", "ppv_npv_source", "readers_folds", "combined"},
    # Its failures and stated scales are counted over every comparison.
    "cutoff-table": {"sensitivity", "specificity", "tp", "fp", "fn", "tn", "n_pos", "n_neg", "n_total"},
    "summary-order": {"minimum", "q1", "median", "q3", "maximum", "limits"},
    "sd-range": {"sd", "minimum", "maximum", "n", "mean"},
    "sd-or-se": {"mean", "sd", "n", "limits"},
    "grim": {"mean", "n", "scoring"},
    "grimmer": {"mean", "sd", "n", "scoring"},
    "independent-t": {"t", "df", "p", "sidedness", "test"},
    "paired-t": {"t", "df", "p", "sidedness", "paired", "test"},
    "one-way-anova": {"f", "df1", "df2", "p", "test"},
    "chi-squared": {"counts[", "chi2", "p", "sidedness", "test"},
    "f-to-p": {"f", "df1", "df2", "p"},
    "z-or-q": {"z", "q", "df", "p", "sidedness"},
    "statistic-to-p": {"t", "chi2", "r", "df", "p", "sidedness"},
    "regression": {"coefficient", "se", "statistic", "df", "p", "sidedness"},  # not the CI: not mapped in v1
    "grim-percentage": {"table", "label", "n", "count_col", "percentage_col", "rows"},  # of a frequency table
}
_TEST_CHECKS = ("independent-t", "paired-t", "one-way-anova", "chi-squared", "f-to-p", "z-or-q", "statistic-to-p")
# What a check's unit lives in: a comparison (DTA results), a summary (a
# Table 1 row, #67), a hypothesis test (#68), a regression row (#69) or a
# frequency row (#49).
# Its counts name it; it is the record's list of that name.
_LEVEL = {"two-by-two": "comparisons", "sens-spec-ci": "comparisons",
          "cutoff-table": "cutoff_sets",  # no list of the record: made of comparisons (cutoff_sets.py)
          "summary-order": "summaries", "sd-range": "summaries", **dict.fromkeys(("sd-or-se", "grim", "grimmer"), "summaries"),
          **dict.fromkeys(_TEST_CHECKS, "tests"),
          "regression": "regressions", "grim-percentage": "frequencies"}
# The list its extraction failures and stated scales are in.
_LIST = {**_LEVEL, "cutoff-table": "comparisons", "grim-percentage": "frequency_tables"}
_SCALED = ("comparisons", "frequency_tables")  # the lists whose items have a proportion field, whose scale is decided
# The reasons a unit of the check can be not mapped (mapper.py).
_NOT_MAPPED = {
    "two-by-two": ("input-error", "occurrences-differ", "missing-group-size"),
    "sens-spec-ci": ("input-error", "occurrences-differ", "missing-group-size"),
    "cutoff-table": ("input-error", "occurrences-differ", "missing-group-size", "same-cutoff", "not-declared"),
    "summary-order": ("input-error", "occurrences-differ"),
    "sd-range": ("input-error", "occurrences-differ", "missing-input"),
    **dict.fromkeys(("sd-or-se", "grim", "grimmer"), ("input-error", "occurrences-differ", "missing-input", "not-declared")),
    **dict.fromkeys(_TEST_CHECKS, ("input-error", "occurrences-differ", "missing-input")),
    **dict.fromkeys(("independent-t", "paired-t", "one-way-anova"), ("input-error", "occurrences-differ", "missing-input", "not-declared")),
    "regression": ("input-error", "occurrences-differ"),
    "grim-percentage": ("input-error", "occurrences-differ", "not-declared"),
}


def _takes(check: str, field: str) -> bool:
    """Whether the check takes this record field (a failure's `field`); of a
    frequency table's part by its own name ("variables[0].rows[1]": rows)."""
    name = re.sub(r"^(?:groups|variables)\[\d+\]\.(\w+)(?:\[\d+\])?$", r"\1", field).removesuffix("_scale")
    return name in _FIELDS[check] or (name.startswith("counts[") and "counts[" in _FIELDS[check])


def takes(check: str, items: str, field: str) -> bool:
    """Whether the check takes this field of the items in this list of a
    paper record ("comparisons", "summaries", ...)."""
    return _LIST[check] == items and _takes(check, field)


def _of_level(record: VerifiedRecord, level: str) -> set[str]:
    """The ids of the record's comparisons, summaries, tests, regression
    rows or frequency tables (`level`, the list's name)."""
    return {c.id for c in getattr(record, level)}


@dataclass(frozen=True)
class VariantRun:
    """One variant of a group, run: a result, or an input error (the
    mapper's, if it could not make the call, or the check's)."""

    variant: Call | Unmapped
    outcome: Outcome | None
    error: str | None

    def to_json(self) -> dict[str, object]:
        v = self.variant.variant
        assert v is not None
        doc: dict[str, object] = {"variant": v.index, "value": v.value, "places": [where(p) for p in v.places]}
        if self.outcome is not None:
            results: list[dict[str, object]] = results_document([self.outcome], None, summary=False)["results"]  # type: ignore[assignment]
            doc.update(results[0])
        else:
            if isinstance(self.variant, Call):
                doc["label"] = self.variant.label
            doc["input_error"] = self.error
        return doc


@dataclass(frozen=True)
class GroupRun:
    """A variant group, every variant run."""

    group: VariantGroup
    variants: tuple[VariantRun, ...]

    @property
    def agree(self) -> bool:
        """Every variant gave a result, all with the same tier."""
        return all(v.outcome for v in self.variants) and len(
            {v.outcome.result.tier for v in self.variants if v.outcome}) == 1

    @property
    def reported(self) -> tuple[int, str]:
        """The variant reported for a group that agrees (its index into
        `variants`) and why: the first printed in a table cell, else the first."""
        for i, v in enumerate(self.variants):
            assert v.variant.variant is not None
            if any(p.kind == "cell" for p in v.variant.variant.places):
                return i, "table cell"
        return 0, "first"

    def detail(self) -> str:
        """Why a group that does not agree gives no result."""
        parts = []
        for v in self.variants:
            assert v.variant.variant is not None
            what = v.outcome.result.tier.value if v.outcome else f"input error: {v.error}"
            parts.append(f"{v.variant.variant.label} ({v.variant.variant.value}): {what}")
        return "; ".join(parts)


@dataclass(frozen=True)
class PaperRun:
    """One paper through the pipeline. `outcomes` holds one result per unit
    that gave one, a variant group whose variants agree included (its
    reported variant), in unit order."""

    name: str  # the record file's stem
    record: VerifiedRecord  # without the abstract's values that the body replaces (#56)
    mapped: Mapped
    outcomes: tuple[tuple[Call, Outcome], ...]
    input_errors: tuple[tuple[Call, str], ...]
    groups: tuple[GroupRun, ...] = ()
    agreement: Diagnostic | None = None  # experimental (#63), apart from results
    abstract: AbstractAgreement | None = None  # abstract against body (#56), apart from results

    def _group(self, unit: Call | VariantGroup) -> GroupRun | None:
        key = (unit.item, unit.check, unit.metric)
        return next((g for g in self.groups if (g.group.item, g.group.check, g.group.metric) == key), None)

    def flagged_items(self) -> list[str]:
        """The items with at least one flag, once each: in unit order, then the
        comparisons that only a cutoff set shows to fit no 2x2 table (the
        module docstring)."""
        flagged = [(c, o) for c, o in self.outcomes if o.result.tier is Tier.INFEASIBLE]
        items = list(dict.fromkeys(c.item for c, o in flagged if not _only_rows(o)))
        for c, o in flagged:
            items += [i for i in _rows_without_table(c, o) if i not in items]
        return items

    def to_json(self) -> dict[str, object]:
        doc = results_document([o for _, o in self.outcomes], self.record.document, summary=True)
        for result, (call, _) in zip(doc["results"], self.outcomes):  # type: ignore[call-overload]
            result["item"] = call.item
            result["declaration_source"] = call.declaration_source
            if call.declared is not None:
                result["declaration"] = {"rule": call.declared.rule, "places": {
                    fact: [where(p) for p in places] for fact, places in call.declared.places.items()}}
            if call.withheld:
                result["not_declared"] = [{"rule": w.rule, "blocker": w.blocker, "detail": w.detail} for w in call.withheld]
            result["sources"] = {f: [where(p) for p in places] for f, places in call.sources.items()}
            result["scales"] = dict(call.scales)
            group = self._group(call) if call.variant else None
            if group is not None:
                index, because = group.reported
                result["occurrences_differ"] = {
                    "field": group.group.field,
                    "reported": index + 1,
                    "reported_because": because,
                    "variants": [v.to_json() for v in group.variants],
                }
        doc["flagged_items"] = self.flagged_items()
        doc["extraction_failures"] = [f.model_dump(mode="json") for f in self.record.failures]
        not_mapped: list[dict[str, object]] = []
        for u in self.mapped.units:
            if isinstance(u, Unmapped):
                not_mapped.append({"item": u.item, "check": u.check, "metric": u.metric,
                                   "reason": u.reason, "fields": list(u.fields), "detail": u.detail})
                if u.not_declared is not None:
                    not_mapped[-1].update(rule=u.not_declared.rule, blocker=u.not_declared.blocker)
            elif isinstance(u, VariantGroup):
                g = self._group(u)
                assert g is not None
                if not g.agree:
                    not_mapped.append({"item": u.item, "check": u.check, "metric": u.metric,
                                       "reason": "depends-on-occurrence", "fields": [u.field],
                                       "detail": g.detail(), "variants": [v.to_json() for v in g.variants]})
        doc["not_mapped"] = not_mapped
        doc["cells_without_pair"] = [
            {"item": c.item, "text": c.text, "place": where(c.source)} for c in self.record.no_pair]
        doc["scale_not_covering"] = [
            {"item": c, "field": f, "place": where(p)} for c, f, p in self.mapped.scale_not_covering
        ]
        doc["input_errors"] = [
            {"item": c.item, "check": c.check, "label": c.label, "message": message}
            for c, message in self.input_errors
        ]
        if self.agreement is not None:
            doc["occurrence_agreement"] = self.agreement.to_json()
        if self.abstract is not None:
            doc["abstract_and_body"] = self.abstract.to_json()
        return doc


def _run(call: Call) -> Outcome | str:
    """The call's outcome, or the check's input error. A cutoff table is
    tried in both directions, since a low value can be the abnormal one: the
    order that gives the better tier is kept, and shown in the inputs."""
    entry = entries([call])[0]
    try:
        outcome = evaluate(entry)
        if call.check == "cutoff-table" and outcome.result.tier in (Tier.INFEASIBLE, Tier.UNUSUAL_ROUNDING):
            rows = entry.values["rows"]
            assert isinstance(rows, list)
            other = evaluate(replace(entry, values={**entry.values, "rows": rows[::-1]}))
            if outcome.result.tier is Tier.UNUSUAL_ROUNDING:
                return other if other.result.tier is Tier.FEASIBLE else outcome
            if other.result.tier is not Tier.INFEASIBLE or _only_rows(outcome) < _only_rows(other):
                return other
        return outcome
    except InputError as e:
        return str(e)


def _rows_without_table(call: Call, o: Outcome) -> list[str]:
    """The comparisons whose row in a cutoff table fits no 2x2 table."""
    if not isinstance(o.result, CutoffTableResult):
        return []
    ids = [f.removesuffix(".cutoff") for f in call.sources if f.endswith(".cutoff")]
    if o.entry.values["rows"] != call.values["rows"]:
        ids.reverse()  # the reversed order gave the better tier
    return [ids[int(name.split()[1]) - 1] for name in o.result.rows_without_table]  # "row 2 (>= 5)"


def _only_rows(o: Outcome) -> bool:
    """Whether a cutoff table is flagged only for rows that fit no 2x2 table
    by themselves (`two-by-two`'s finding): the other rows can be ordered."""
    return (isinstance(o.result, CutoffTableResult) and bool(o.result.rows_without_table)
            and not o.result.conflicts)


def run_paper(name: str, record: PaperRecord, document: Document) -> PaperRun:
    """Verify, map and run one paper. A call the check refuses (an input
    error) is kept apart; the others still run. Every variant of a group
    is run (see the module docstring)."""
    everything = verify(record, document)
    verified = body_first(everything)
    mapped = map_record(verified)
    outcomes: list[tuple[Call, Outcome]] = []
    errors: list[tuple[Call, str]] = []
    groups: list[GroupRun] = []
    for unit in mapped.units:
        if isinstance(unit, Call):
            ran = _run(unit)
            if isinstance(ran, str):
                errors.append((unit, ran))
            else:
                outcomes.append((unit, ran))
        elif isinstance(unit, VariantGroup):
            variants = []
            for v in unit.variants:
                if isinstance(v, Unmapped):
                    variants.append(VariantRun(v, None, v.detail))
                else:
                    ran = _run(v)
                    variants.append(VariantRun(v, None, ran) if isinstance(ran, str) else VariantRun(v, ran, None))
            group = GroupRun(unit, tuple(variants))
            groups.append(group)
            if group.agree:
                chosen = group.variants[group.reported[0]]
                assert isinstance(chosen.variant, Call) and chosen.outcome is not None
                outcomes.append((chosen.variant, chosen.outcome))
    return PaperRun(name, verified, mapped, tuple(outcomes), tuple(errors), tuple(groups), diagnose(verified),
                    compare(everything))


# --- Summary ---------------------------------------------------------------------------------

Unit = tuple[str, str, str | None]  # (paper, item, metric)


def _count_units(units: Iterable[Unit], level: str = "comparisons") -> dict[str, int]:
    units = set(units)
    return {
        "papers": len({u[0] for u in units}),
        level: len({u[:2] for u in units}),
        "calls": len(units),
    }


# The inventory's quantities (#47) that count as a check's inputs present.
_PRESENT = {
    "two-by-two": ("two_by_two", "sens_spec"),
    "sens-spec-ci": ("sens_spec_ci",),
    "cutoff-table": ("cutoff_tables",),
    "summary-order": ("summary_order",),
    "sd-range": ("sd_range",),
    "sd-or-se": ("mean_sd",),
    "grim": ("mean_sd",),
    "grimmer": ("mean_sd",),
    "independent-t": ("independent_t",),
    "paired-t": ("paired_t",),
    "one-way-anova": ("one_way_anova",),
    "chi-squared": ("chi_squared",),
    "f-to-p": ("f_to_p",),
    "z-or-q": ("z_or_q",),
    "statistic-to-p": ("statistic_to_p",),
    "regression": ("regression",),
    "grim-percentage": ("counts_with_percentages",),
}
# The statements one of which a check's rule needs too, for its inputs to be present.
_PRESENT_STATED = {"sd-or-se": ("scale_range", "eligibility_limits"),
                   "grim": ("integer_scoring",), "grimmer": ("integer_scoring",)}
# Why a unit does not have all the check needs, so the inventory need not have it.
_LACKING = ("missing-group-size", "missing-input", "not-declared")


_FIVE_NUMBERS = ("minimum", "q1", "median", "q3", "maximum")


def _lone(u: Call | Unmapped | VariantGroup) -> bool:
    """Whether a summary-order unit has one of the five numbers only: the
    inventory asks for at least two."""
    return u.check == "summary-order" and isinstance(u, Call) and sum(f in u.values for f in _FIVE_NUMBERS) < 2


def _is_present(check: str, inventory: Inventory) -> bool:
    stated = _PRESENT_STATED.get(check)
    return any(inventory.printed(q) for q in _PRESENT[check]) and (
        stated is None or any((inventory.statements or {}).get(s) for s in stated))


def _check_summary(check: str, runs: list[PaperRun], inventories: dict[str, Inventory] | None = None) -> dict[str, object]:
    def unit(run: PaperRun, obj: Call | Unmapped | VariantGroup) -> Unit:
        return (run.name, obj.item, obj.metric)

    def _count(units: Iterable[Unit]) -> dict[str, int]:
        return _count_units(units, _LEVEL[check])

    groups = [(run, g) for run in runs for g in run.groups if g.group.check == check]
    agree = [(run, g.group) for run, g in groups if g.agree]
    depends = [(run, g.group) for run, g in groups if not g.agree]
    calls = [(run, c) for run in runs for c in run.mapped.calls if c.check == check] + agree
    unmapped = [(run, u) for run in runs for u in run.mapped.unmapped if u.check == check]
    errors = [(run, c) for run in runs for c, _ in run.input_errors if c.check == check]
    results = [(run, c, o) for run in runs for c, o in run.outcomes if c.check == check]
    failures = [f for run in runs for f in run.record.failures
                if _takes(check, f.field) and f.item in _of_level(run.record, _LIST[check])]
    made = [c for run in runs for c in run.mapped.all_calls if c.check == check]
    scale_errors = [(run, u) for run in runs for u in _scale_errors(run.mapped) if u.check == check]
    not_covering = [(run.name, c) for run in runs for c, f, _ in run.mapped.scale_not_covering if _takes(check, f)]
    extracted = calls + depends + unmapped
    present = None if inventories is None else {
        run.name for run in runs if _is_present(check, inventories[run.record.document])}
    notes: dict[str, set[Unit]] = {}
    for run, c, o in results:
        for code in {n.code for n in o.result.notes}:
            notes.setdefault(code, set()).add(unit(run, c))
    summary: dict[str, object] = {
        "declaration_source": DECLARATION_SOURCE[check],
        "present": None if present is None else {"papers": len(present)},
        "extracted_not_present": None if present is None else _count(
            unit(r, u) for r, u in extracted
            if r.name not in present and not (isinstance(u, Unmapped) and u.reason in _LACKING) and not _lone(u)),
        "extraction_failures": {r: sum(f.reason == r for f in failures) for r in REASONS},
        "extracted": _count(unit(r, u) for r, u in extracted),
        "not_mapped": {
            **{reason: _count(unit(r, u) for r, u in unmapped if u.reason == reason)
               for reason in _NOT_MAPPED[check]},
            "depends-on-occurrence": _count(unit(r, g) for r, g in depends),
        },
        "variant_groups": {
            "agree": _count(unit(r, g) for r, g in agree),
            "depends-on-occurrence": _count(unit(r, g) for r, g in depends),
        },
        "mapped": _count(unit(r, c) for r, c in calls),
        "input_errors": _count(unit(r, c) for r, c in errors),
        "results": _count(unit(r, c) for r, c, _ in results),
        "checked": _count(unit(r, c) for r, c, o in results if o.result.tier is not Tier.NOT_CHECKABLE),
        "tiers": {
            tier.value: _count(unit(r, c) for r, c, o in results if o.result.tier is tier) for tier in Tier
        },
        "notes": {code: _count(units) for code, units in sorted(notes.items())},
        "flags": _count(unit(r, c) for r, c, o in results if o.result.tier is Tier.INFEASIBLE),
    }
    if "rule" in DECLARATION_SOURCE[check]:
        by_rule = [(r, c, rule) for r, c, _ in results for rule in c.rules]
        summary["rules"] = {rule: _count(unit(r, c) for r, c, k in by_rule if k == rule)
                            for rule in sorted({k for *_, k in by_rule})}
        by_blocker = [(unit(r, u), u.not_declared.blocker) for r, u in unmapped if u.not_declared]
        by_blocker += [(unit(r, c), w.blocker) for r, c, _ in results for w in c.withheld]
        summary["not_declared_by"] = {blocker: _count(u for u, k in by_blocker if k == blocker)
                                      for blocker in sorted({k for _, k in by_blocker})}
    if check == "sens-spec-ci":
        summary["method_named"] = _methods_named(runs)
    if check == "chi-squared":
        summary["test_named"] = _tests_named(runs)
    if check == "grim-percentage":
        unread = [run.name for run in runs for _ in run.record.no_pair]
        summary["cells_without_pair"] = {"papers": len(set(unread)), "cells": len(unread)}
    if check == "grim":
        could = {(run.name, s.id) for run in runs for s in run.record.summaries if mean_could_fail(s)}
        summary["mean_could_fail"] = {"papers": len({name for name, _ in could}), "summaries": len(could)}
    if _LIST[check] in _SCALED:
        summary["scale"] = {
            "values": {s: sum(list(c.scales.values()).count(s) for c in made) for s in SCALE_SOURCES},
            "input_errors": _count(unit(r, u) for r, u in scale_errors),
            "scale-not-covering": {
                "papers": len({name for name, _ in not_covering}),
                _LIST[check]: len(set(not_covering)),
                "occurrences": len(not_covering),
            },
        }
    return summary


def _methods_named(runs: list[PaperRun]) -> dict[str, object]:
    """How many papers name the method of a CI of sensitivity or
    specificity, and which (a paper can name several)."""
    named: dict[str, set[str]] = {}
    for run in runs:
        paper = Paper(run.record)
        for c in run.record.comparisons:
            if any(getattr(c, f"{m}_ci_{side}") for m in CI_METRICS for side in ("lower", "upper")):
                for method in quoted_methods(c, paper):
                    named.setdefault(method, set()).add(run.name)
    unknown = named.pop("not-recognised", set())
    papers: set[str] = set().union(*named.values())
    return {"papers": len(papers), "by_method": {m: len(named[m]) for m in sorted(named)},
            "not_recognised": {"papers": len(unknown - papers)}}


def _tests_named(runs: list[PaperRun]) -> dict[str, object]:
    """How many tables of counts, and papers, have the test behind their p
    (or χ²) named, and which; and how many print a p alone, which is tested
    only if it is named (ADR 0017)."""
    def count(of: list[tuple[str, str]]) -> dict[str, int]:
        return {"papers": len({name for name, _ in of}), "tests": len(of)}

    tests = [(run.name, h, quoted_test(h)) for run in runs for h in run.record.tests
             if any(h.cells().values()) and (h.p or h.chi2) and not h.paired]
    named = [(name, h.id) for name, h, test in tests if test not in (None, "not-recognised")]
    alone = [(name, h.id) for name, h, _ in tests if not h.chi2]
    return {
        **count(named),
        "by_test": {t: count(found) for t in ("chi-squared", "fisher", "other")
                    if (found := [(name, h.id) for name, h, test in tests if test == t])},
        "not_recognised": count([(name, h.id) for name, h, test in tests if test == "not-recognised"]),
        "p_alone": {**count(alone), "named": count([t for t in named if t in alone])},
    }


def _scale_errors(mapped: Mapped) -> list[Unmapped]:
    """The units, and variants of a group, not mapped for an input error
    about the scale (#66)."""
    out = [u for u in mapped.unmapped if u.scale]
    for g in mapped.groups:
        out += [v for v in g.variants if isinstance(v, Unmapped) and v.scale]
    return out


def _agreement_summary(runs: list[PaperRun]) -> dict[str, object]:
    """The experimental agreement diagnostic (#63), counted over the
    corpus: papers with a field printed two or more times, those with a
    disagreement, the fields per verdict, and each paper's counts. Apart
    from the checks' counts: never a tier or a flag."""
    diagnostics = [(run.name, run.agreement) for run in runs if run.agreement is not None]
    totals = {k: sum(d.counts()[k] for _, d in diagnostics) for k in ("several", "agree", "disagree", "undecidable")}
    return {
        "experimental": True,
        "papers": sum(1 for _, d in diagnostics if d.several),
        "papers_with_disagreement": sum(1 for _, d in diagnostics if d.disagree),
        **totals,
        "by_paper": [{"paper": name, **d.counts()} for name, d in diagnostics],
    }


def _abstract_summary(runs: list[PaperRun]) -> dict[str, object]:
    """The values printed in both the abstract and the body (#56), over the
    corpus and per paper. Apart from the checks' counts: never a flag."""
    found = [(run.name, run.abstract) for run in runs if run.abstract is not None]
    return {
        "papers": sum(1 for _, a in found if a.both),
        "papers_with_disagreement": sum(1 for _, a in found if a.disagreements),
        **{k: sum(a.counts()[k] for _, a in found) for k in ("both", "agree", "disagree", "undecidable")},
        "by_paper": [{"paper": name, **a.counts()} for name, a in found],
    }


def summarise(runs: list[PaperRun], not_read: list[dict[str, str]],
              inventories: list[Inventory] | None = None) -> dict[str, object]:
    """The corpus summary of the papers run, and of the records not read;
    with the inventories (#47) if given, over the papers that have both."""
    papers = {"records": len(runs) + len(not_read), "read": len(runs), "not_read": len(not_read)}
    by_document = None if inventories is None else {i.document: i for i in inventories}
    left_out: list[dict[str, str]] = []
    if by_document is not None:
        read = {run.record.document for run in runs}
        for document in sorted(read | set(by_document)):
            if document not in read:
                left_out.append({"paper": document, "reason": "no-usable-record"})
            elif document not in by_document:
                left_out.append({"paper": document, "reason": "no-inventory"})
            elif by_document[document].quantities is None:
                left_out.append({"paper": document, "reason": "unusable-inventory"})
        out = {paper["paper"] for paper in left_out}
        runs = [run for run in runs if run.record.document not in out]
        papers["counted"] = len(runs)
    failures = [f for run in runs for f in run.record.failures]
    flagged = [run.flagged_items() for run in runs]
    return {
        "summary_version": SUMMARY_VERSION,
        "papers": papers,
        "left_out": left_out,
        "present_from": ("the inventory (#47): papers whose inputs are printed in the abstract or the body"
                         if inventories is not None else "no inventory given: every 'present' is null"),
        "extraction_failures": {
            "papers": sum(1 for run in runs if run.record.failures),
            "occurrences": len(failures),
            "by_reason": {r: sum(f.reason == r for f in failures) for r in REASONS},
        },
        "flags": {"papers": sum(1 for items in flagged if items), "items": sum(map(len, flagged))},
        "checks": {check: _check_summary(check, runs, by_document) for check in CHECKS},
        "inventory": None if inventories is None else summarise_inventories(inventories),
        "occurrence_agreement": _agreement_summary(runs),
        "abstract_and_body": _abstract_summary(runs),
        "not_read": not_read,
    }


# --- Corpus ----------------------------------------------------------------------------------

def run_corpus(records: Path, papers: Path, out: Path = DEFAULT_OUT, inventory: Path | None = None) -> dict[str, object]:
    """Run every `*.json` record in `records` against `papers/<document>.xml`;
    write `<record>.json` per paper and `summary.json` under `out`; return
    the summary. `inventory` is a directory of stored inventories
    (`python -m dtacheck.pipeline.inventory`): the summary then counts the
    papers with both a record and an inventory. A record that cannot be read, or whose document is
    missing or does not match, is listed as not read."""
    runs: list[PaperRun] = []
    not_read: list[dict[str, str]] = []
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(records.glob("*.json")):
        try:
            record = PaperRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as e:
            not_read.append({"record": path.name, "reason": f"not a paper record: {e}"})
            continue
        xml = papers / f"{record.document}.xml"
        if not xml.exists():
            not_read.append({"record": path.name, "reason": f"no document {xml.name}"})
            continue
        try:
            run = run_paper(path.stem, record, parse_jats(xml.read_bytes(), source=xml.name))
        except ValueError as e:  # not well-formed XML; a record for another document
            not_read.append({"record": path.name, "reason": str(e)})
            continue
        runs.append(run)
        (out / f"{path.stem}.json").write_text(json.dumps(run.to_json(), indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
    summary = summarise(runs, not_read, None if inventory is None else load_inventories(inventory))
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary
