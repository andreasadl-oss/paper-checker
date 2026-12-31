"""The mappers: a verified paper record -> check calls (issue #46).

Which printed values go into which check input is decided here, in code,
never by the LLM (ADR 0002). The unit is a comparison (GLOSSARY.md): each
comparison gets one `two-by-two` call, and one `sens-spec-ci` call per
metric (sensitivity, specificity) with a CI limit extracted. Rules (ADR 0020 to 0023)
add what these, the test checks and `regression` take declared: interval_rules.py,
comparison_rules.py, named_test.py, ordinary_p.py, group_tests.py, regression_rules.py.
Such a call is made without what a rule
does not declare (`Call.withheld`). Each summary
(a Table 1 row, #67) gets one `summary-order` call if any of its minimum,
q1, median, q3 or maximum is extracted (one alone is called: the check
then says nothing could be tested), and one `sd-range` call if its SD is
extracted with a minimum or a maximum, and one `sd-or-se` call if its mean
and SD are extracted and a rule finds the variable's stated range
(summary_rules.py). The same rule gives `summary-order` its limits; where it
does not hold, that call is made without them. A mean gets one `grim` call,
and with an SD one `grimmer` call, if a rule finds its items scored in whole
numbers, on the n printed in its own table row. Each hypothesis test (#68) gets
the units its printed statistic allows (`_test_units`: independent-t or
paired-t, one-way-anova, chi-squared, f-to-p, z-or-q, statistic-to-p).
Each regression row (#69) gets one `regression` call if any of its
coefficient, SE, statistic or p is extracted (one alone is called, as for
summary-order); its CI is not mapped in v1. Each frequency row (#49, one
category in one group, read from the cells of a frequency table) gets
one `grim-percentage` call if a rule (rules.py) declares it. Comparisons that differ only in their cutoff
(cutoff_sets.py, #49) get one `cutoff-table` call together; its `item` is
their ids joined, and its fields are named `<comparison id>.<field>`. A unit's `item` is the id of
its item (GLOSSARY.md: a comparison, summary, test, regression row or
frequency row; unique across all five). A **unit** is
one such potential call; a unit is *extracted* when at least one of its
values passed the provenance check, and each extracted unit is either
mapped (a `Call`), a variant group (a `VariantGroup`, below) or not
mapped (an `Unmapped`, with its reason).

The record's field names are the checks' input names, so the mapping is
direct: every value field the check takes is passed when present. Nothing
is derived: the checks themselves fill n_pos = TP + FN and n_neg = FP + TN
from printed cells. Per field, each occurrence is `read` (decimal marks and
thousands by field kind), and the occurrences must `agree` (#63): their
rounding intervals overlap ("86.0" in a "%" column and "86%" in the text
agree; "86%" and "87%" do not). When they agree the field uses one value,
the most precise (`most_precise`: most decimals on one scale; ties -> the
first in a table cell, else the first printed), and names every place. A
field whose occurrences disagree, or whose scale is undecidable ("86" and
"0.86", both without `%`), *differs*.

A unit is not mapped when:

- **input-error**: an occurrence cannot be read as its field's kind (a
  count `1,23`); a stated percent contradicts the field's other places;
  or the call's values with neither `%` nor a stated scale are some above
  1 and some at most 1, so no one scale reads them all (Scale, below);
- **occurrences-differ**: two or more fields the call takes each have
  occurrences that differ. The call is not made at all, though
  it could be without those fields, so the number of variants stays
  small: a mapping outcome, not a tier or a flag;
- **missing-group-size**: the checks need n_pos and n_neg (each printed,
  or given by its two cells), or n_total; without them they stop with an
  input error, so the call is not made;
- **missing-input**: sd-range needs sd, minimum, maximum and n, and stops
  with an input error without any of them; a test's check its required
  inputs (each group's mean, SD and n; every count of its table; df1 and
  df2 for f-to-p; df for a Q or statistic-to-p);
- **same-cutoff**: two comparisons of a cutoff set have the same cutoff;
- **not-declared**: the check runs only on a declaration, and the rule that
  would derive it (ADR 0015; rules.py) does not hold; or, for a group check
  (independent-t, paired-t, one-way-anova), the paper speaks of log values (ADR 0022). The unit names the
  rule and what stopped it (`blocker`). In a variant group every variant
  must be declared, else the whole unit is not.

A test (#68) takes the mean, SD and n of the summaries it names in
`groups`, as fields named `<summary id>.<field>` ("s1.mean": its places in
the summary), so agreement, variants and sources work on them as on any
field; a paired test's n is the n both summaries print, as one field `n`.
A group that names no summary is an input error. The sidedness, when
stated, is read to "two-sided" or "one-sided" (read.py) and passed to the
checks that take it; with none stated, none is passed (the checks'
default). A p is read as `ReportedP` reads it, and occurrences agree if
their claims overlap ("< .05" and "= .032"). Lists are assembled for the
check: `groups` for one-way-anova, `table` for chi-squared.

A summary's statistics are **measures** (read.py): read on the scale
printed, with no stated scale and no guess, so the Scale rules below are
the comparisons' only; a summary's call has no `scales`.

**Variant groups** (decided 2026-12-20). When the occurrences of exactly
one field the call takes differ ("86" in a table, "87%" in the text), the
unit is a `VariantGroup`: one call per distinct value of
that field, in the order first printed, everything else the same. Each
variant's label says so (`c1 | variant 1/2 of sensitivity | ...`) and
names only the places that printed its value. A variant whose values mix
scales is an input error (an `Unmapped` in the group); the runner then
gives the group no result. The runner runs every variant and keeps a
result only if all give the same tier (`runner.py`).

**Scale** (#66). Each value's scale is decided, in order, by:

1. **sign**: a `%` printed on the value;
2. **stated**: a verified stated scale (`<field>_scale`) that covers the
   occurrence: a header cell covers a cell below it in a column it spans,
   or along its row if it is the row label (column 0); a table's caption
   or footnote covers all its cells; one in a paragraph or a figure
   caption covers occurrences at that same place. A scale that covers none
   of its field's values is not applied, and is listed in
   `Mapped.scale_not_covering` (not an extraction failure).
   The value is then passed with a `%` written on ("86" under
   "Sensitivity (%)" -> "86%"), as a check reads a sign;
3. **guess**: the call's one `percent` switch, for the values left: true
   if they are all above 1 (a proportion is at most 1), false if all are
   at most 1 (or none is left). A mix is an input error.

A value printed without its own `%` and at most 1 under a stated percent
(`read.py`, `scale_contradicted`: "0.86" under "Sensitivity (%)", "0.8"
under "Prevalence (%)") is an input error, never resolved, alone or beside
other places: it could be a proportion or a small percentage (decided
2026-12-23; "1.00" 2026-12-31). Only a frequency row's is read as a percentage where its printed
count and n leave no other reading ("1 (0.7)" of 150), or as 0 in "0 (0.0)" (rules.py). So is one without its own `%`
that no stated scale covers though one stands in its table row, in a cell
that is no label (`scale_beside`): it may or may not be about the value.
Since only a percent is stated, a `%` sign never contradicts
a stated scale. Every input error about the
scale (a contradiction, or a guess that cannot read the values) is marked
`scale`, and each call names where each value's scale came from (`scales`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from dataclasses import field as _field
from fractions import Fraction
from typing import Callable, Iterable, Literal, Mapping

from dtacheck.errors import InputError
from dtacheck.pipeline.abstract import body_first
from dtacheck.pipeline.comparison_rules import AVERAGING, averaging, is_averaged, one_count_per_patient, own_prevalence, ppv_npv_source, prevalence_left_out
from dtacheck.pipeline.cutoff_sets import VALUES as CUTOFF_ROW_VALUES
from dtacheck.pipeline.cutoff_sets import CutoffSet, cutoff_places, cutoff_sets
from dtacheck.pipeline.group_tests import group_test, log_transformed
from dtacheck.pipeline.interval_rules import ci_level, ci_method
from dtacheck.pipeline.named_test import named_test
from dtacheck.pipeline.occurrences import field_kind, scale_beside, scale_covers, scale_places, stated_percent, where
from dtacheck.pipeline.ordinary_p import ordinary_p
from dtacheck.pipeline.regression_rules import row_ordinary_p, statistic_name
from dtacheck.pipeline.read import agree, decided, most_precise, read, scale_contradicted
from dtacheck.pipeline.rules import Declaration, Declared, Facts, NotDeclared, n_percent, stopped
from dtacheck.pipeline.summary_rules import mean_items, order_limits, own_n, spread_items, spread_limits
from dtacheck.pipeline.words import Paper
from dtacheck.reported import Reported
from dtacheck.schema.provenance import Verified, VerifiedRecord, place
from dtacheck.schema.record import (
    METRICS,
    Comparison,
    FrequencyRow,
    FrequencyTable,
    HypothesisTest,
    Item,
    Kind,
    Pointer,
    RegressionRow,
    Summary,
)

__all__ = [
    "CHECKS", "DECLARATION_SOURCE", "SCALE_SOURCES", "Call", "Mapped", "ScaleSource", "Unmapped", "Variant",
    "VariantGroup", "field_kind", "map_record", "not_covering", "stated_percent", "where",
]

CHECKS = ("two-by-two", "sens-spec-ci", "cutoff-table", "summary-order", "sd-range", "sd-or-se", "grim", "grimmer", "independent-t", "paired-t", "one-way-anova",
          "chi-squared", "f-to-p", "z-or-q", "statistic-to-p", "regression", "grim-percentage")
# ADR 0015: a rule (rules.py, summary_rules.py) declares what these take; the
# others take no declaration (a test's or regression row's sidedness is an
# extracted fact, #68, #69). A check marked "none or rule" runs without its
# declarations too, so its source is each call's own (`Call.declaration_source`).
DECLARATION_SOURCE: Mapping[str, str] = {
    **{check: "none" for check in CHECKS}, "grim-percentage": "rule", "sd-or-se": "rule", "grim": "rule", "grimmer": "rule",
    **dict.fromkeys(("two-by-two", "summary-order", "sens-spec-ci", "chi-squared", "f-to-p", "z-or-q", "statistic-to-p",
                     "independent-t", "paired-t", "one-way-anova", "regression"), "none or rule")}

_SIZES = ("n_pos", "n_neg", "n_total")
_CELLS = ("tp", "fp", "fn", "tn")
# The inputs both checks share, in the registry's order.
_TWO_BY_TWO = _SIZES + METRICS + _CELLS
CI_METRICS = ("sensitivity", "specificity")  # the metrics sens-spec-ci takes a CI for
_RESTS_ON = {"sensitivity": ("tp", "fn", "accuracy", "ppv", "npv"), "specificity": ("fp", "tn", "accuracy", "ppv", "npv")}

Reason = Literal["input-error", "occurrences-differ", "missing-group-size", "missing-input", "same-cutoff", "not-declared"]
REASONS: tuple[Reason, ...] = ("input-error", "occurrences-differ", "missing-group-size", "missing-input", "same-cutoff", "not-declared")

# A summary's units (#67): summary-order takes any of the five-number
# summary; sd-range an SD with its range, n and (optional) mean. Record
# fields are named as the inputs.
_ORDER = ("minimum", "q1", "median", "q3", "maximum")
_SD_RANGE = ("sd", "minimum", "maximum", "n", "mean")
_SD_RANGE_REQUIRED = ("sd", "minimum", "maximum", "n")
_SD_OR_SE = {"mean": "mean", "sd": "spread", "n": "n"}
# regression (#69): the inputs, in the check's order, and those it tests (a
# df or a sidedness only qualifies them).
_REGRESSION = ("coefficient", "se", "statistic", "df", "p", "sidedness")
_REGRESSION_TESTED = ("coefficient", "se", "statistic", "p")

ScaleSource = Literal["sign", "stated", "guess"]
SCALE_SOURCES: tuple[ScaleSource, ...] = ("sign", "stated", "guess")


@dataclass(frozen=True)
class Variant:
    """Which variant of a group a call (or a variant's input error) is: the
    field whose occurrences differ, the value used (as read), the places
    that print it, and the variant's number, from 1, of how many."""

    field: str
    value: str
    places: tuple[Pointer, ...]
    index: int
    of: int

    @property
    def label(self) -> str:
        return f"variant {self.index}/{self.of} of {self.field}"


@dataclass(frozen=True)
class Call:
    """One check call: the inputs, as `dtacheck run` takes them (counts as
    ints, reported values as strings), and for each record field used, the
    occurrences it came from."""

    item: str
    check: str
    values: dict[str, object]
    percent: bool
    sources: dict[str, tuple[Pointer, ...]]  # record field -> places, in input order; stated scales after their field
    metric: str | None = None  # sens-spec-ci: the metric whose CI this is
    variant: Variant | None = None  # set for a call in a variant group
    scales: dict[str, ScaleSource] = _field(default_factory=dict)  # proportion field -> where its value's scale came from
    # The rules that declared something, as one (ADR 0015; `rules`), and those
    # that did not hold for a check that runs without them too.
    declared: Declared | None = None
    withheld: tuple[NotDeclared, ...] = ()

    @property
    def label(self) -> str:
        """The item id, the variant if any, and every occurrence used,
        field by field."""
        parts = [f"{name}: {', '.join(where(p) for p in places)}" for name, places in self.sources.items()]
        variant = [self.variant.label] if self.variant else []
        return " | ".join([self.item, *variant, *parts])

    @property
    def declaration_source(self) -> str:
        return "rule" if self.declared else "none"

    @property
    def rules(self) -> tuple[str, ...]:
        """The names of the rules that declared something."""
        return tuple(self.declared.rule.split(_AND)) if self.declared else ()


@dataclass(frozen=True)
class Unmapped:
    """An extracted unit for which no call is made, and why. `fields` names
    the fields at fault (missing ones, for missing-group-size)."""

    item: str
    check: str
    metric: str | None
    reason: Reason
    fields: tuple[str, ...]
    detail: str
    variant: Variant | None = None  # set for a variant of a group that is an input error
    scale: bool = False  # an input error about the scale (#66)
    not_declared: NotDeclared | None = None  # the rule that did not hold, and what stopped it


@dataclass(frozen=True)
class VariantGroup:
    """An extracted unit one of whose fields has occurrences that
    differ (#63): one variant per distinct value, each a call or, if its
    values cannot be called, an input error."""

    item: str
    check: str
    metric: str | None
    field: str
    variants: tuple[Call | Unmapped, ...]


@dataclass(frozen=True)
class Mapped:
    """What the mapper makes of one record: each extracted unit once, as a
    call, a variant group or unmapped, in item order."""

    units: tuple[Call | VariantGroup | Unmapped, ...]
    # (item, field, place) of each stated scale that covers none of
    # its field's values: not applied (#66)
    scale_not_covering: tuple[tuple[str, str, Pointer], ...] = ()

    @property
    def calls(self) -> tuple[Call, ...]:
        """The units mapped to one call (variant groups not included)."""
        return tuple(u for u in self.units if isinstance(u, Call))

    @property
    def groups(self) -> tuple[VariantGroup, ...]:
        return tuple(u for u in self.units if isinstance(u, VariantGroup))

    @property
    def unmapped(self) -> tuple[Unmapped, ...]:
        return tuple(u for u in self.units if isinstance(u, Unmapped))

    @property
    def all_calls(self) -> tuple[Call, ...]:
        """Every call to run, in unit order: each mapped unit's call and
        every variant's call (a variant that is an input error has none)."""
        out: list[Call] = []
        for u in self.units:
            if isinstance(u, Call):
                out.append(u)
            elif isinstance(u, VariantGroup):
                out += [v for v in u.variants if isinstance(v, Call)]
        return tuple(out)


@dataclass(frozen=True)
class _Unit:
    """One potential call, before reading: the check, the metric (or the
    statistic, for z-or-q and statistic-to-p), each field it takes and the
    input it goes to (`groups[0].mean` and `table[0][1]` are assembled
    into the check's lists), the occurrences extracted, the fields the
    check cannot do without, places used that are no value (where a test
    is stated paired), an input error found before any value is read, and
    for a check that needs a declaration the rule that derives it, with the
    fields only the rule reads: it turns them into inputs (`by_rule`).
    `barred`: a rule that says why this paper's units of the check are not run.
    `kinds`: fields read otherwise than the record declares.
    `optional`: rules whose declarations the check runs without too. Each
    adds what it declares, or is listed as withheld; None: it does not
    apply here."""

    check: str
    metric: str | None
    inputs: dict[str, str]
    present: dict[str, list[Verified]]
    required: tuple[str, ...] = ()
    extra: dict[str, tuple[Pointer, ...]] = _field(default_factory=dict)
    error: tuple[tuple[str, ...], str] | None = None
    rule: Callable[[Mapping[str, str]], Declaration] | None = None
    reads_as_percent: Callable[[], bool] | None = None  # settles a bare value up to 1 under a stated "%"
    by_rule: tuple[str, ...] = ()
    barred: Callable[[], NotDeclared | None] | None = None
    kinds: Mapping[str, Kind] = _field(default_factory=dict)
    optional: tuple[Callable[[Mapping[str, str]], Declaration | None], ...] = ()
    # cutoff-table: inputs that are no value (each row's cutoff), and the
    # comparison each `<id>.<field>` belongs to.
    labels: dict[str, str] = _field(default_factory=dict)
    owners: Mapping[str, Comparison[Verified]] = _field(default_factory=dict)

    def kind(self, field: str) -> Kind:
        return self.kinds.get(field) or field_kind(field)

    def owner(self, c: Item | CutoffSet, field: str) -> tuple[Item, str]:
        """The item a field's occurrences are listed in, and its name there."""
        if isinstance(c, CutoffSet):
            return self.owners[field], field.rsplit(".", 1)[-1]
        return c, field


def _on(rule: Callable[..., Declaration | None], *of: object) -> Callable[[Mapping[str, str]], Declaration | None]:
    """A rule that reads the item and the paper only, not the call's values."""
    return lambda _: rule(*of)


def _units(c: Item, facts: Facts, summaries: Mapping[str, Summary[Verified]]) -> list[_Unit]:
    """Each unit of the comparison, summary, test, regression row or
    frequency row that has a value extracted, in order."""
    if isinstance(c, HypothesisTest):
        return _test_units(c, summaries, facts.paper)
    present = c.values()
    if isinstance(c, FrequencyRow):
        row = c
        fields = ("percentage", "count", "n", "denominator")
        return [_Unit("grim-percentage", None, {f: f for f in fields}, {f: present[f] for f in fields if f in present},
                      rule=lambda values: n_percent(row, facts, values), by_rule=("n", "denominator"),
                      reads_as_percent=lambda: facts.reads_as_percent(row))]
    if isinstance(c, RegressionRow):
        # One regression call if the row prints any value the check tests
        # (one alone is called, and the check says nothing could be tested);
        # a df or sidedness alone is none, and the CI is not mapped in v1.
        if not any(f in present for f in _REGRESSION_TESTED):
            return []
        inputs = {f: f for f in _REGRESSION}
        return [_Unit("regression", None, inputs, {f: occ for f, occ in present.items() if f in inputs},
                      optional=(_on(statistic_name, c, facts.paper), _on(row_ordinary_p, c, facts.paper)))]

    def unit(check: str, metric: str | None, inputs: dict[str, str], **kw: object) -> _Unit:
        return _Unit(check, metric, inputs, {f: occ for f, occ in present.items() if f in inputs and occ}, **kw)  # type: ignore[arg-type]

    units: list[_Unit] = []
    if isinstance(c, Summary):
        # summary-order: any of the five numbers (one alone is called, and
        # the check says nothing could be tested); sd-range: an SD printed
        # with a minimum or a maximum (an SD alone is no range check);
        # sd-or-se: a mean with its SD; grim: a mean; grimmer: both.
        s = c
        if any(f in present for f in _ORDER):
            units.append(unit("summary-order", None, {f: f for f in _ORDER},
                              optional=(lambda values: order_limits(s, facts, values),)))
        if "sd" in present and ("minimum" in present or "maximum" in present):
            units.append(unit("sd-range", None, {f: f for f in _SD_RANGE}, required=_SD_RANGE_REQUIRED))
        if "mean" in present and "sd" in present:
            units.append(unit("sd-or-se", None, _SD_OR_SE, required=tuple(_SD_OR_SE),
                              rule=lambda values: spread_limits(s, facts, values)))
        if "mean" in present:
            # The n of its own table row alone, where there is one: the
            # header's may count participants without a score.
            present = {**present, **({"n": own} if (own := own_n(s)) else {})}
            units.append(unit("grim", None, {"mean": "mean", "n": "n"}, required=("mean", "n"),
                              rule=lambda values: mean_items(s, facts, values)))
            if "sd" in present:
                units.append(unit("grimmer", None, {"mean": "mean", "sd": "sd", "n": "n"}, required=("mean", "sd", "n"),
                                  rule=lambda values: spread_items(s, facts, values)))
        return units
    d, paper = c, facts.paper
    present = {**present, "prevalence": own_prevalence(d, paper)}
    if any(present.get(f) for f in _TWO_BY_TWO):
        means = {"accuracy_definition": tuple(o.source for o in d.accuracy_definition)} if d.accuracy else {}
        units.append(unit("two-by-two", None, {f: f for f in _TWO_BY_TWO}, extra=means,
                          optional=(lambda values: ppv_npv_source(d, paper, values), lambda values: prevalence_left_out(d, paper),
                                    *(_on(averaging, d, m, paper) for m in CI_METRICS))))
    # A value averaged over readers or folds is no count, nor is what rests on
    # it (ADR 0019): two-by-two sets them aside, sens-spec-ci is not given them.
    averaged = [m for m in CI_METRICS if is_averaged(d, m, paper)]
    aside = {f for m in averaged for f in (m, *_RESTS_ON[m])}
    present = {f: occ for f, occ in present.items() if f not in aside}
    for m in CI_METRICS:
        lower, upper = f"{m}_ci_lower", f"{m}_ci_upper"
        if lower in present or upper in present:
            units.append(unit("sens-spec-ci", m, {lower: "lower", upper: "upper", **{f: f for f in _TWO_BY_TWO}},
                              optional=(*(_on(rule, d, m, paper) for rule in (ci_method, ci_level, one_count_per_patient)),
                                        lambda values: ppv_npv_source(d, paper, values, sample_only=True))))
    return units


def _test_units(h: HypothesisTest[Verified], summaries: Mapping[str, Summary[Verified]], paper: Paper) -> list[_Unit]:
    """A hypothesis test's units (#68), in this order:

    - independent-t: a t with two groups, not stated paired; paired-t: the
      same, stated paired (n: the pairs, as both summaries print n);
    - one-way-anova: an F with two or more groups, not stated paired;
    - chi-squared: a table of counts, not stated paired (McNemar's test is
      not computed);
    - f-to-p: an F (needs df1 and df2);
    - z-or-q: a Z; a Q (needs df);
    - statistic-to-p: a t, a chi2 or an r (needs df), one unit each; no chi2
      whose whole table goes to chi-squared, which tests more (issue #78).

    A t or F with groups goes to both its group check and its p check: the
    one recomputes the statistic from the summaries, the other p from the
    statistic. A p with groups but no statistic printed is no unit: it may
    come from another test (Mann-Whitney, ...). A group named that is no
    summary in the record makes its units an input error."""
    own = h.values()
    fields: dict[str, list[Verified]] = dict(own)
    for g in h.groups:
        if g in summaries:
            for stat in ("mean", "sd", "n"):
                if occ := getattr(summaries[g], stat):
                    fields[f"{g}.{stat}"] = occ
    unknown = [g for g in h.groups if g not in summaries]
    error = (("groups",), f"groups {', '.join(map(repr, unknown))} name no summary in the record") if unknown else None
    paired = tuple(o.source for o in h.paired)

    def unit(check: str, metric: str | None, inputs: dict[str, str], required: tuple[str, ...] = (),
             extra: dict[str, tuple[Pointer, ...]] | None = None, grouped: bool = False, **kw: object) -> _Unit:
        present = {f: fields[f] for f in inputs if fields.get(f)}
        return _Unit(check, metric, inputs, present, required, extra or {}, error if grouped else None, **kw)  # type: ignore[arg-type]

    units: list[_Unit] = []
    tested = {"p": "p", "sidedness": "sidedness"}

    def grouped(check: str, statistic: Literal["t", "paired", "f"], group: dict[str, str], more: dict[str, str],
                extra: dict[str, tuple[Pointer, ...]] | None = None) -> _Unit:
        """A check that recomputes the t or F from the summaries. The df, as
        printed, says whether it is that test's (ADR 0022)."""
        dfs = ("df1", "df2") if statistic == "f" else ("df",)
        return unit(check, None, {**group, **more, **{d: d for d in dfs}}, tuple(group), extra, grouped=True,
                    kinds=dict.fromkeys(dfs, "df"), barred=lambda: log_transformed(paper),
                    optional=(_on(group_test, h, statistic, paper), _on(ordinary_p, h, "f" if statistic == "f" else "t", paper)))

    if "t" in own and len(h.groups) == 2:
        a, b = h.groups
        if paired:
            # The pairs: the n each summary prints, every place once.
            ns = [o for g in (a, b) for o in fields.get(f"{g}.n", [])]
            fields["n"] = list({place(o): o for o in ns}.values())
            group = {f"{a}.mean": "mean1", f"{a}.sd": "sd1", f"{b}.mean": "mean2", f"{b}.sd": "sd2", "n": "n"}
            units.append(grouped("paired-t", "paired", group, {"t": "t", **tested}, {"paired": paired}))
        else:
            group = {f"{g}.{stat}": f"{stat}{k}" for k, g in enumerate((a, b), 1) for stat in ("mean", "sd", "n")}
            units.append(grouped("independent-t", "t", group, {"t": "t", **tested}))
    if "f" in own and len(h.groups) >= 2 and not paired:
        group = {f"{g}.{stat}": f"groups[{k}].{stat}" for k, g in enumerate(h.groups) for stat in ("mean", "sd", "n")}
        units.append(grouped("one-way-anova", "f", group, {"f": "f", "p": "p"}))
    cells = {name: f"table{name.removeprefix('counts')}" for name in h.cells()}
    whole_table = bool(cells) and all(name in own for name in cells) and not paired
    if any(name in own for name in cells) and not paired:
        units.append(unit("chi-squared", None, {**cells, "chi2": "chi2", **tested}, tuple(cells),
                          optional=(_on(named_test, h, paper),)))
    if "f" in own:
        units.append(unit("f-to-p", None, {"f": "f", "df1": "df1", "df2": "df2", "p": "p"}, ("df1", "df2"),
                          optional=(_on(ordinary_p, h, "f", paper),)))
    if "z" in own:
        units.append(unit("z-or-q", "z", {"z": "z", **tested}, optional=(_on(ordinary_p, h, "z", paper),)))
    if "q" in own:
        units.append(unit("z-or-q", "q", {"q": "q", "df": "df", **tested}, ("df",), optional=(_on(ordinary_p, h, "q", paper),)))
    for stat in ("t", "chi2", "r"):
        if stat in own and not (stat == "chi2" and whole_table):
            units.append(unit("statistic-to-p", stat, {stat: stat, "df": "df", **tested}, ("df",),
                              optional=(_on(ordinary_p, h, stat, paper),)))
    return units


def _cutoff_unit(s: CutoffSet) -> _Unit:
    """The cutoff-table unit of a set: its rows in order, then the group
    sizes. The cutoff is a label, as printed (in a table cell, if any)."""
    inputs, present, labels, owners = {}, {}, {}, {}
    cutoffs: dict[str, tuple[Pointer, ...]] = {}
    for k, c in enumerate(s.rows):
        places = cutoff_places(c)
        labels[f"rows[{k}].cutoff"] = next((o for o in places if o.source.kind == "cell"), places[0]).text
        cutoffs[f"{c.id}.cutoff"] = tuple(o.source for o in places)
        for m in CUTOFF_ROW_VALUES:
            if occ := getattr(c, m):
                field = f"{c.id}.{m}"
                inputs[field], present[field], owners[field] = f"rows[{k}].{m}", occ, c
    return _Unit("cutoff-table", None, {**inputs, **{n: n for n in s.sizes}}, {**present, **s.sizes}, extra=cutoffs,
                 labels=labels, owners=owners)


def _missing_group_size(present: Mapping[str, object]) -> tuple[str, ...]:
    """The sizes to give when the checks could not tell the group sizes."""
    if "n_total" in present:
        return ()
    pos = "n_pos" in present or ("tp" in present and "fn" in present)
    neg = "n_neg" in present or ("fp" in present and "tn" in present)
    if pos and neg:
        return ()
    return tuple(name for name, known in (("n_pos", pos), ("n_neg", neg)) if not known) + ("n_total",)


def _missing(unit: _Unit) -> tuple[Reason, tuple[str, ...], str] | None:
    """Why a unit cannot be called for want of an input the check needs."""
    if unit.check in ("two-by-two", "sens-spec-ci"):
        if missing := _missing_group_size(unit.present):
            return "missing-group-size", missing, "give n_pos and n_neg (or the cells that make them), or n_total"
    elif missing := tuple(f for f in unit.required if f not in unit.present):
        return "missing-input", missing, f"{unit.check} needs {', '.join(unit.required)}"
    return None


def not_covering(c: Comparison[Verified] | FrequencyTable[Verified],
                 rows: Iterable[FrequencyRow[Verified]] = ()) -> list[tuple[str, Pointer]]:
    """(field, place) of each stated scale that covers none of its field's
    occurrences: never applied, and not an extraction failure (#66). For a
    frequency table, each `label` over none of the record's frequency `rows`
    read from it."""
    if isinstance(c, FrequencyTable):
        own = [r for r in rows if r.of.startswith(f"{c.id}.")]
        return [("label", s.source) for s in c.label
                if not any(scale_covers(r, s, o) for r in own for o in (*r.count, *r.percentage))]
    return [
        (f, s.source) for f, scales in c.scales().items() for s in scales
        if not any(scale_covers(c, s, o) for o in getattr(c, f))
    ]


def _source(printed: str, stated: bool) -> ScaleSource:
    return "sign" if printed.endswith("%") else "stated" if stated else "guess"


def _percent(values: Mapping[str, str]) -> bool:
    """The call's percent switch, from its reported values printed without
    `%`: all above 1, true; all at most 1 (or none), false; else an input
    error."""
    bare = {name: v for name, v in values.items() if not v.endswith("%")}
    above = {name for name, v in bare.items() if Reported(v).exact().lo > Fraction(1)}
    if above and len(above) < len(bare):
        raise InputError(
            "values printed without % are some above 1 and some at most 1, so neither "
            f"proportions nor percentages read them all: {', '.join(f'{k}={v}' for k, v in bare.items())}"
        )
    return bool(above)


def _map_unit(c: Item | CutoffSet, unit: _Unit
              ) -> Call | VariantGroup | Unmapped:
    check, metric, present = unit.check, unit.metric, unit.present

    def unmapped(reason: Reason, fields: tuple[str, ...], detail: str) -> Unmapped:
        return Unmapped(c.id, check, metric, reason, fields, detail)

    if isinstance(c, CutoffSet) and c.problem:
        return unmapped(*c.problem)
    if unit.error:
        return unmapped("input-error", *unit.error)
    read_values: dict[str, list[str]] = {}
    errors: dict[str, str] = {}
    for f, occ in present.items():
        try:
            read_values[f] = [read(o.text, unit.kind(f)) for o in occ]
        except InputError as e:
            errors[f] = str(e)
    if errors:
        return unmapped("input-error", tuple(errors), "; ".join(f"{f}: {e}" for f, e in errors.items()))
    stated = {f: stated_percent(*unit.owner(c, f)) if unit.kind(f) == "proportion" else [False] * len(occ)
              for f, occ in present.items()}
    contradicted = tuple(f for f, values in read_values.items()
                         if unit.kind(f) == "proportion" and scale_contradicted(values, stated[f]))
    if contradicted and not (unit.reads_as_percent and unit.reads_as_percent()):
        detail = "; ".join(
            f"{f}: a value up to 1 without its own % under a stated percent could be a proportion "
            "or a small percentage, not guessed: "
            + ", ".join(f"{o.text!r} at {where(o.source)}" + (" (stated %)" if s else "")
                        for o, s in zip(present[f], stated[f]))
            for f in contradicted
        )
        return Unmapped(c.id, check, metric, "input-error", contradicted, detail, scale=True)
    beside = {f: found for f in present if unit.kind(f) == "proportion" and (found := scale_beside(*unit.owner(c, f)))}
    if beside:
        detail = "; ".join(f"{f}: {o.text!r} at {where(o.source)} has no % of its own, and the percent stated at "
                           f"{where(s.source)} in its row does not cover it"
                           for f, found in beside.items() for o, s in found)
        return Unmapped(c.id, check, metric, "input-error", tuple(beside), detail, scale=True)
    # Each occurrence on its decided scale: a stated percent written on as "%".
    values_on_scale = {f: decided(values, stated[f]) for f, values in read_values.items()}
    sources = {f: [_source(v, s) for v, s in zip(read_values[f], stated[f])] for f in read_values}
    agreed: dict[str, tuple[str, ScaleSource] | None] = {}
    for f, values in values_on_scale.items():
        if agree(values, unit.kind(f)) == "agree":
            cells = [o.source.kind == "cell" for o in present[f]]
            k = most_precise(values, unit.kind(f), cells)
            agreed[f] = (values[k], sources[f][k])
        else:
            agreed[f] = None
    differ = tuple(f for f, v in agreed.items() if v is None)
    if len(differ) > 1:
        detail = "; ".join(
            f"{f}: " + ", ".join(f"{o.text!r} at {where(o.source)}" for o in present[f]) for f in differ
        )
        return unmapped("occurrences-differ", differ, detail)
    if missing := _missing(unit):
        return unmapped(*missing)
    if unit.barred and (why := unit.barred()):
        return Unmapped(c.id, check, metric, "not-declared", (), why.detail, not_declared=why)
    places = {f: tuple(o.source for o in occ) for f, occ in present.items()}

    def declare(chosen: dict[str, tuple[str, ScaleSource]]) -> list[Declaration] | Unmapped:
        values = {f: v for f, (v, _) in chosen.items()}
        found = [d for rule in unit.optional if (d := rule(values)) is not None]
        if unit.rule is not None:
            needed = unit.rule(values)
            if isinstance(needed, NotDeclared):
                return Unmapped(c.id, check, metric, "not-declared", (), needed.detail, not_declared=needed)
            found.insert(0, needed)
        return found

    if not differ:
        chosen = {f: v for f, v in agreed.items() if v is not None}
        declared = declare(chosen)
        return declared if isinstance(declared, Unmapped) else _call(c, unit, chosen, places, None, declared)
    (field,) = differ
    distinct = list(dict.fromkeys(values_on_scale[field]))  # in the order first printed
    variants: list[Call | Unmapped] = []
    for i, value in enumerate(distinct, 1):
        own = [k for k, v in enumerate(values_on_scale[field]) if v == value]
        own_places = tuple(present[field][k].source for k in own)
        variant = Variant(field, value, own_places, i, len(distinct))
        chosen = {f: v or (value, sources[field][own[0]]) for f, v in agreed.items()}  # only `field` has none
        declared = declare(chosen)
        if isinstance(declared, Unmapped):
            return declared
        variants.append(_call(c, unit, chosen, {**places, field: own_places}, variant, declared))
    return VariantGroup(c.id, check, metric, field, tuple(variants))


def _call(
    c: Item | CutoffSet, unit: _Unit,
    chosen: dict[str, tuple[str, ScaleSource]], places: dict[str, tuple[Pointer, ...]], variant: Variant | None,
    declarations: list[Declaration],
) -> Call | Unmapped:
    """The call with one value per field (as read, on its decided scale),
    or an input error if the values left to the guess mix scales."""
    check, metric = unit.check, unit.metric
    guessed = {f: v for f, (v, src) in chosen.items() if unit.kind(f) == "proportion" and src == "guess"}
    try:
        percent = _percent(guessed)
    except InputError as e:
        return Unmapped(c.id, check, metric, "input-error", tuple(guessed), str(e), variant, scale=True)
    values: dict[str, int | str] = {"metric": metric} if metric and check == "sens-spec-ci" else {**unit.labels}
    sources: dict[str, tuple[Pointer, ...]] = {}
    scales: dict[str, ScaleSource] = {}
    for f, name in unit.inputs.items():  # input order
        if f in chosen:
            v, src = chosen[f]
            if f not in unit.by_rule:
                values[name] = int(v) if unit.kind(f) == "count" else v
            sources[f] = places[f]
            if unit.kind(f) == "proportion":
                scales[f] = src
                if stated := scale_places(*unit.owner(c, f), places[f]):
                    sources[f"{f}_scale"] = stated
    sources.update({k: v for k, v in unit.extra.items() if v})
    declared = _together([d for d in declarations if isinstance(d, Declared)])
    inputs = {**_assemble(values), **(declared.inputs if declared else {})}
    return Call(c.id, check, inputs, percent, sources, metric, variant, scales, declared,
                tuple(d for d in declarations if isinstance(d, NotDeclared)))


_AND = " + "


def _together(declared: list[Declared]) -> Declared | None:
    """What several rules declared for one call, as one."""
    if not declared:
        return None
    return Declared(_AND.join(d.rule for d in declared), {k: v for d in declared for k, v in d.inputs.items()},
                    {k: v for d in declared for k, v in d.places.items()})


# An input that is one element of a check's list: "groups[0].mean" (a
# group's statistic), "table[0][1]" (a count).
_ELEMENT = re.compile(r"^(\w+)\[(\d+)\](?:\.(\w+)|\[(\d+)\])$")


def _assemble(flat: dict[str, int | str]) -> dict[str, object]:
    """The inputs as the check takes them: list elements gathered into
    their list (`groups`: a list of {mean, sd, n}; `rows`: of {cutoff,
    sensitivity, specificity, tp, ...}; `table`: rows of counts), in order, at the place of their first element."""
    out: dict[str, object] = {}
    for name, v in flat.items():
        m = _ELEMENT.match(name)
        if m is None:
            out[name] = v
            continue
        items = out.setdefault(m[1], [])
        assert isinstance(items, list)
        i = int(m[2])
        while len(items) <= i:
            items.append({} if m[3] else [])
        if m[3]:
            items[i][m[3]] = v
        else:
            items[i].append(v)  # cells come in column order
    return out


def map_record(record: VerifiedRecord) -> Mapped:
    """The check calls and variant groups for a verified paper record, and
    the extracted units that give none: the comparisons' units, then the
    summaries' (#67), the tests' (#68), the regression rows' (#69), the
    frequency rows' (#49) and the cutoff sets' (#49). A value in the abstract
    is used only where the body prints none (#56, abstract.py)."""
    record = body_first(record)
    summaries = {s.id: s for s in record.summaries}
    facts = Facts(record)
    # cutoff-table takes no declaration of averages (ADR 0019), so rows of them are left out, and listed.
    averages = {c.id for c in record.comparisons if any(is_averaged(c, m, facts.paper) for m in CI_METRICS)}
    counted = record.model_copy(update={"comparisons": [c for c in record.comparisons if c.id not in averages]})
    sets = cutoff_sets(counted)
    units = [_map_unit(s, _cutoff_unit(s)) for s in sets]
    left_out: list[Unmapped] = []
    for s in cutoff_sets(record):
        if not (ids := [c.id for c in s.rows if c.id in averages]):
            continue
        why = stopped(AVERAGING, "averaged", " + ".join(ids))
        rest = {c.id for c in s.rows} - averages
        # One set is one unit: that of the rows left, if they still make a set.
        if (k := next((k for k, t in enumerate(sets) if rest & {c.id for c in t.rows}), None)) is None:
            left_out.append(Unmapped(" + ".join(ids), "cutoff-table", None, "not-declared", (), why.detail, not_declared=why))
        elif isinstance(call := units[k], Call):
            units[k] = replace(call, withheld=(*call.withheld, why))
    scaled: list[Comparison[Verified] | FrequencyTable[Verified]] = [*record.comparisons, *record.frequency_tables]
    return Mapped(
        (*(_map_unit(c, unit) for c in record.groups for unit in _units(c, facts, summaries)),
         *units, *left_out),
        tuple((c.id, f, place) for c in scaled for f, place in not_covering(c, record.frequencies)),
    )
