"""Rules: fixed code that derives a check's declaration from extracted,
verified facts (ADR 0015, declaration source *rule*; agreed on issue #49).

The frame every rule keeps:

- The extractor only points to a place and copies its words, and the
  provenance check confirms they are there. The rule then **tests the
  words against a fixed pattern**; the extractor putting a value in some
  field never declares anything by itself.
- A rule has **blockers**: words or conditions that stop it. It reads the
  whole text of the place and what the table says around the value
  (`Verified.context`, `Verified.around`), so a blocker counts whether or
  not the extractor copied it.
- A rule returns `Declared` (its name, the check inputs it sets, the places
  it rests on) or `NotDeclared` (its name, a fixed short code for what
  stopped it, and why in words). The mapper makes a call of the one and a
  `not-declared` unit of the other; the check never runs undeclared.
- What is unsure is not declared. A rule may miss data that qualify, but a
  wrong declaration flags honest data.

A rule is a function (item, facts, values) -> Declaration: `facts` is the
paper's verified record, read once for all its units (`Facts`), and `values`
the value the call uses for each of the item's fields, as read (one variant
of a variant group at a time). A new rule is a function, named on its unit in
mapper.py: here for frequency rows, in summary_rules.py for summaries, in
interval_rules.py and comparison_rules.py for comparisons, in named_test.py and
ordinary_p.py for a test's p (ADR 0020, 0021), in group_tests.py for a t or F beside its
groups (ADR 0022) and in regression_rules.py for regression rows (ADR 0023).

**`n-percent`** (rule 1: `binary_data` for `grim-percentage`). A frequency
row's percentage is a count over a number of participants when:

- one table cell of the body prints the count and the percentage and nothing else
  ("45 (30.0)", "45/144 (31.2%)", "30.0% (45)"), or two cells of one row do,
  one each;
- a header over it, its row's label, a heading above it that prints its
  variable, or the table's caption or a footnote says "n (%)" or an
  equivalent (`_N_PERCENT`); or, for two cells, the one's header says "n"
  and the other's "%", and nothing more;
- the group's n is printed (or the cell's own denominator).

The denominators accepted: every whole number from the count up to n (some
may be missing); the cell's own; every total of the row and of the groups'
sizes, i.e. every sum over some of the table's columns with this one and
every single other column that could be the total, and every n printed for the
whole sample. Blockers are listed at `_BLOCKERS`.

**`n-percent-complete`** (rule 2, on top of rule 1). When the counts of the
variable's categories add up to n, nobody is missing or counted twice, so
of the numbers up to n only n is left. Not when a category stands for the
missing ("Unknown"), or the percentages show that some categories were left
out of them: then somebody *is* missing, and rule 1 stands.

**A small percentage** (decided 2026-12-23). "1 (0.7)" under "n (%)" could be
0.7% or a proportion (#66). It is read as 0.7% when only that is possible
with the printed count: some denominator rule 1 accepts gives it (1/150 =
0.67%), and none gives the proportion (no 1/d is 0.7). Otherwise it stays an
input error: "2 (0.1)" may be 2/20. "0 (0.0)" is 0 on either scale, whatever
the denominator, so it is read too.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import combinations
from math import ceil, floor
from typing import Iterable, Literal, Mapping, Union

from dtacheck.errors import InputError
from dtacheck.pipeline.occurrences import printed_values, scale_covers, stated_percent
from dtacheck.pipeline.read import read, scale_contradicted
from dtacheck.pipeline.words import UNIT, UNIT_PLURAL_ONLY, Paper
from dtacheck.reported import Interval, Reported
from dtacheck.schema.provenance import PERCENT_FIRST, TableContext, Verified, VerifiedRecord, normalise
from dtacheck.schema.record import CellPointer, FrequencyGroup, FrequencyRow, Pointer, Summary

__all__ = ["BLOCKERS", "Blocker", "Declaration", "Declared", "Facts", "NotDeclared", "n_percent",
           "stopped"]

Blocker = Literal[
    "not-in-body", "cell-format", "footnote", "no-n-percent", "other-statistic", "weighted",
    "other-denominator", "no-group-n", "n-of-other-column", "count-above-n", "other-unit", "n-not-confirmed",
    "total-unknown", "too-many-groups",
    # The rules on summaries (summary_rules.py):
    "not-stated", "no-pattern", "several-limits", "observed-range", "one-group", "not-eligibility", "per-item",
    "other-scale", "not-named", "limits-differ", "one-limit", "no-sd-label",
    "n-not-in-row", "not-whole", "raters", "items-differ",
    # The rules on comparisons, tests and regression rows (interval_rules.py,
    # comparison_rules.py, named_test.py, ordinary_p.py, group_tests.py, regression_rules.py):
    "stated-elsewhere", "methods-differ", "other-level", "clustered", "averaged", "p-changed", "may-be-exact", "log-transformed",
    "prevalence-stated", "several-prevalences", "not-b-over-se",
]
# What can stop a rule: rules 1 and 2 in the order tested, then the rules on
# summaries, on comparisons and on tests.
_BLOCKERS: Mapping[Blocker, str] = {
    "not-in-body": "the count and the percentage are printed in a header or in the abstract",
    "cell-format": "the cell prints more than a count and its percentage",
    "footnote": "the cell or its row label cites a footnote that does not state n (%)",
    "no-n-percent": "no header, row label, caption or footnote over the cell states n (%)",
    "other-statistic": "the row's label (or header) names another statistic (a mean, a median, an SD)",
    "weighted": "the table says its values are weighted, imputed, adjusted or transformed, or a change",
    "other-denominator": "the table states what its percentages are of, or the variable's own percentages show it",
    "no-group-n": "the size of the group is not printed",
    "n-of-other-column": "the n is another column's, or the table prints another n over the cell",
    "count-above-n": "the count is above the group's n",
    "other-unit": "the row counts something other than participants (lesions, eyes, ...)",
    "n-not-confirmed": "no other row of the column shows that its percentages are of n",
    "total-unknown": "another column's count or n is not known, so neither is the total",
    "too-many-groups": "more columns than are searched for totals",
    "not-stated": "no place is given that states it",
    "no-pattern": "the words quoted do not match the rule's pattern",
    "several-limits": "the sentence states several limits, so which is whose is not sure",
    "observed-range": "the range is of the values seen, not of those possible",
    "one-group": "the limit is stated for one group only",
    "not-eligibility": "the sentence does not state the limit as a condition for taking part",
    "per-item": "the range is of an item, a subscale or one category",
    "other-scale": "the limit and the row are, or may be, in different units",
    "not-named": "the row's variable is not what the words are about",
    "limits-differ": "the places state different limits",
    "one-limit": "only one end is stated, and the check needs both",
    "no-sd-label": "nothing around the value says that the spread is an SD, or something says SE",
    "n-not-in-row": "n is not printed in the value's cell or its own table row",
    "not-whole": "the score may be made of other than whole numbers",
    "raters": "the scores may be averages over raters or occasions",
    "items-differ": "the places state different numbers of items",
    "stated-elsewhere": "it is stated only for other values, or in a place that is not about the whole paper",
    "methods-differ": "more than one method (or test) is named for the value",
    "other-level": "the paper states another confidence level than 95%",
    "clustered": "the paper counts something other than patients, or several results per patient",
    "averaged": "the value is averaged over readers or folds, or may be",
    "prevalence-stated": "the paper speaks of another prevalence for PPV and NPV",
    "several-prevalences": "several prevalences are stated, so which is the value's is not sure",
    "p-changed": "the p may be corrected, adjusted, weighted, simulated, exact, or a test for trend",
    "may-be-exact": "the p of such a test is often exact, and the paper does not say that it is asymptotic",
    "log-transformed": "the paper speaks of log values, and a t or F of those is not that of the means and SDs",
    "not-b-over-se": "the statistic may not be the coefficient over the printed SE (likelihood ratio, penalised, bootstrapped, standardised)",
}
BLOCKERS: tuple[Blocker, ...] = tuple(_BLOCKERS)

N_PERCENT = "n-percent"
N_PERCENT_COMPLETE = "n-percent-complete"


@dataclass(frozen=True)
class Declared:
    """A declaration a rule derived: the check inputs it sets (the
    declaration itself among them), and each fact's places."""

    rule: str
    inputs: Mapping[str, object]
    places: Mapping[str, tuple[Pointer, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class NotDeclared:
    """Why a rule derived nothing: the blocker's code and why in words."""

    rule: str
    blocker: Blocker
    detail: str


Declaration = Union[Declared, NotDeclared]


# --- Words -----------------------------------------------------------------------------------
# Tested on normalised text ("n (%)", no space before "%").

_COUNT_WORD = r"(?:n|nos?\.?|numbers?|counts?|frequenc(?:y|ies)|patients|participants|subjects|cases)"
_PERCENT_WORD = r"(?:%|percent(?:ages?)?\b|per cent\b)"
# "n (%)", "No. (%)", "n/N (%)", "n, %", "number of patients (percentage)",
# "counts and percentages", and reversed "% (n)". Not "n (% of lesions)" or
# "n (% change)".
_N_PERCENT = re.compile(
    rf"(?i)(?<!\w){_COUNT_WORD}(?:\s?/\s?n)?(?: of [a-z -]{{1,30}}?)?\s?(?:[(\[,;/&|]|and|with)?\s?{_PERCENT_WORD}"
    r"(?!\s?(?:of\b|change|difference|reduction|increase|decrease|CI\b))"
    rf"|{PERCENT_FIRST}")
# The headers of a count's own column and of its percentage's: "n" and "%".
_COUNT_HEADER = re.compile(r"(?i)\W*(?:n|nos?\.?|numbers?|counts?|frequenc(?:y|ies))(?: of [a-z -]{1,30})?\W*")
_PERCENT_HEADER = re.compile(rf"(?i)[^\w%]*{_PERCENT_WORD}[^\w%]*")
_STATISTIC = re.compile(r"(?i:\b(?:means?|medians?|average|interquartile|standard (?:deviation|error))\b)|\b(?:SDs?|IQR|SEM?)\b|±")
_RANGE = re.compile(r"(?i)\brange\b")  # beside n (%) in a caption, another statistic; in a label ("normal range") not
# Not "T2-weighted" or "diffusion-weighted": an image.
_WEIGHTED = re.compile(r"(?i)(?<![\w*-])(?<![Tt][12] )weighted|probability[- ]weight|\bimput(?:ed|ation)")
_ADJUSTED = re.compile(r"(?i)\b(?:adjusted|standardi[sz]ed|estimated|percent(?:age)? change|change from)\b|% change")
# A note that says what the percentages are of; "available" or "missing" data
# is what the denominators from the count up to n already allow.
_PERCENT_OF = re.compile(r"(?i)\bpercent\w*[^.;]*\b(?:based on|calculated|relative to|refer|"
                         r"of (?:the|all|total)(?! (?:the )?(?:participants|patients|subjects|cases|controls))|out of|per)\b"
                         r"|\bdenominator|\brow percent")
_MISSING_DATA = re.compile(r"(?i)\b(?:available|missing|complete data)\b")
_UNIT = re.compile(rf"(?i)\b(?:(?:{UNIT}|masse)s?|(?:{UNIT_PLURAL_ONLY})s)\b")
_LEFT_OUT = re.compile(
    r"(?i)\b(?:missing|unknown|unclear|unspecified|undetermined|indeterminate|unavailable|unrecorded|declined|refused|"
    r"no (?:data|answer|information|response)|n/?a|nr|nd|not \w+)\b")
_N_IS = re.compile(r"\b[nN]\s*=\s*(\d+(?:[ ,\u00a0\u2009\u202f]\d{3})*)")


def _ns(texts: Iterable[str]) -> list[int]:
    """Every "n = X" printed in the texts, in order."""
    out = []
    for text in texts:
        for m in _N_IS.finditer(text):
            try:
                out.append(int(read(re.sub(r"\s", ",", m[1]), "count")))
            except InputError:
                continue
    return out


# --- Shares ----------------------------------------------------------------------------------

def _share(text: str) -> Reported:
    """A percentage as read: with its "%", or a bare number above 1."""
    return Reported(text, percent=not text.endswith("%") and Reported(text).exact().lo > 1)


def _fits(count: int, of: int, share: Reported) -> bool:
    return of > 0 and Fraction(count, of) in share.conventional()


def _span(count: int, share: Reported) -> tuple[int, int | None]:
    """The first and last d with count/d printed as the share (none: no
    last), for a count above 0."""
    i = share.conventional()
    first = ceil(count / i.hi) if i.hi > 0 else 0
    return max(first, count), floor(count / i.lo) if i.lo > 0 else None


def _possible(count: int, share: Interval, up_to: int, others: Iterable[int]) -> bool:
    """Whether the count over some whole number from itself up to `up_to`,
    or over one of the others, lies in the share's interval."""
    first = max(count, 1, ceil(count / share.hi))
    return any(d >= max(count, 1) and Fraction(count, d) in share
               for d in (*(d for d in (first, first + 1) if d <= up_to), *others))  # first + 1: an open end


@dataclass(frozen=True)
class _Printed:
    """A frequency row in a table: its count's cell, and its count,
    percentage and n where each has one value (`counts`, `ns`: every value
    its places print)."""

    row: FrequencyRow[Verified]
    cell: CellPointer
    counts: tuple[int, ...]
    ns: tuple[int, ...]
    share: Reported | None

    @property
    def count(self) -> int | None:
        return self.counts[0] if len(self.counts) == 1 else None

    def fits(self, n: int) -> bool:
        return self.count is not None and self.share is not None and _fits(self.count, n, self.share)


class Facts:
    """One paper's verified record as the rules read it; what is read of a
    table is kept, since every unit in it asks for it."""

    def __init__(self, record: VerifiedRecord) -> None:
        self.record = record
        self.paper = Paper(record)
        self._tables: dict[str, list[_Printed]] = {}

    def frequencies_in(self, table: str) -> list[_Printed]:
        """Every frequency row with its count in a cell of the table."""
        if table not in self._tables:
            self._tables[table] = [p for row in self.record.frequencies for p in self._read(row, table)]
            # The totals need every count and n of the table first.
            self._tables[table] = [replace(p, share=self._small(p)) if p.share is None else p for p in self._tables[table]]
        return self._tables[table]

    def _read(self, row: FrequencyRow[Verified], table: str) -> list[_Printed]:
        cells = [o.source for o in row.count if isinstance(o.source, CellPointer) and o.source.table == table]
        if not cells:
            return []
        shares = printed_values(row, "percentage")
        counts, ns = (tuple(int(v) for v in printed_values(row, f)) for f in ("count", "n"))
        share = _share(shares[0]) if len(shares) == 1 else None
        return [_Printed(row, cell, counts, ns, share) for cell in cells]

    def reads_as_percent(self, row: FrequencyRow[Verified]) -> bool:
        """Whether a row's bare percentage up to 1 can only be a percentage,
        or is 0 of a count of 0."""
        return any(p.row.id == row.id and p.share is not None
                   for o in row.count if isinstance(o.source, CellPointer) for p in self.frequencies_in(o.source.table))

    def _small(self, p: _Printed) -> Reported | None:
        """The share of a row that prints a bare value up to 1 under "n (%)",
        if only a percentage is possible, or both are 0 (the module docstring)."""
        own = [int(v) for v in printed_values(p.row, "denominator")]
        sizes = p.ns or own
        try:
            (text,) = [read(o.text, "proportion") for o in p.row.percentage]
        except InputError:
            return None
        if p.count is None or not scale_contradicted([text], stated_percent(p.row, "percentage")):
            return None
        if p.count == 0 and Fraction(text) == 0:
            return Reported(text + "%")
        if len(sizes) != 1:
            return None
        if Fraction(text) == 1:  # a proportion of 1 is everyone: "2 (1)" of 150 is 1%
            return Reported(text + "%") if p.count < sizes[0] else None
        totals = _totals(p.count, sizes[0], p.cell, self._tables[p.cell.table])
        if isinstance(totals, NotDeclared):
            return None
        others = {*totals, *own, *_whole_sample(self.record)}
        percent = Reported(text + "%")
        if (_possible(p.count, percent.conventional(), sizes[0], others)
                and not _possible(p.count, Reported(text).unusual(), sizes[0], others)):
            return percent
        return None


# --- n (%) -----------------------------------------------------------------------------------

def stopped(rule: str, blocker: Blocker, detail: str = "") -> NotDeclared:
    """What a rule returns when a blocker stops it."""
    return NotDeclared(rule, blocker, _BLOCKERS[blocker] + (f": {detail}" if detail else ""))


def _blocked(blocker: Blocker, detail: str = "") -> NotDeclared:
    return stopped(N_PERCENT, blocker, detail)


def n_percent(row: FrequencyRow[Verified], facts: Facts, values: Mapping[str, str]) -> Declaration:
    """Rules 1 and 2 for a frequency row (the module docstring)."""
    if not row.count or row.count[0].abstract:
        return _blocked("not-in-body")
    (counted,), (percentage,) = row.count, row.percentage  # read from the cells: one place each
    cell = counted.source
    assert isinstance(cell, CellPointer)
    if counted.around is None or percentage.around is None:  # a header cell
        return _blocked("not-in-body")
    around, apart = counted.around, percentage.source != cell
    if apart:  # what stands over or is cited by either cell is about both
        around = around.model_copy(update={
            f: tuple(dict.fromkeys((*getattr(around, f), *getattr(percentage.around, f))))
            for f in ("column_headers", "footnotes")})
    count, share = int(values["count"]), _share(values["percentage"])
    own = int(values["denominator"]) if "denominator" in values else None
    if not _only_the_pair(counted, percentage):
        return _blocked("cell-format", repr(counted.context) + (f", {percentage.context!r}" if apart else ""))

    # What it is called: the row's label, with the variable's name wherever
    # the extractor finds it, and the headings above.
    named = [o for o in (*row.variable, *row.category) if isinstance(o.source, CellPointer) and o.source.table == cell.table]
    labels = [*around.row_labels, *(o.context or "" for o in named)]
    stated = _states_n_percent(row, counted, percentage, around, labels)
    if isinstance(stated, NotDeclared):
        return stated
    cited = [f for f in around.footnotes if not (stated.source.kind == "footnote" and stated.source.footnote == f)]
    if cited:
        return _blocked("footnote", ", ".join(cited))
    headings = [text for _, text in around.headings]
    everywhere = [*labels, *headings, *around.column_headers, stated.context or ""]
    if hits := [t for t in everywhere if _WEIGHTED.search(t) or _ADJUSTED.search(normalise(t))] + [
            t for t in around.notes if _WEIGHTED.search(t)]:
        return _blocked("weighted", repr(hits[0]))
    if hits := [t for t in around.notes if _PERCENT_OF.search(t) and not _MISSING_DATA.search(t)]:
        return _blocked("other-denominator", repr(hits[0]))

    # The group's n.
    if "n" not in values and own is None:
        return _blocked("no-group-n")
    size = int(values["n"]) if "n" in values else own
    assert size is not None
    if "n" in values and (why := _not_its_n(row, cell, around, labels, size)):
        return _blocked("n-of-other-column", why)
    if count > max(size, own or 0):
        return _blocked("count-above-n", f"{count} of {size}")
    if own is None and not any(_UNIT.search(t) for t in around.column_headers):
        if hits := [t for t in (*labels, *headings) if _UNIT.search(t) and size not in _ns([t])]:
            return _blocked("other-unit", repr(hits[0]))

    table = facts.frequencies_in(cell.table)
    column = [p for p in table if p.cell.col == cell.col]
    siblings = [p for p in column if _same_variable(p.row, row)] if row.category else []
    if own is None:
        if why := _of_another_number(siblings, size):
            return _blocked("other-denominator", why)
        confirming = _confirms(size, [p for p in column if p.cell.row != cell.row])
        if isinstance(confirming, NotDeclared):
            return confirming
    else:
        confirming = ()

    # The totals.
    totals = _totals(count, size, cell, table)
    if isinstance(totals, NotDeclared):
        return totals
    others = totals | _whole_sample(facts.record) | ({own} if own is not None else set())
    complete = own is None and bool(row.variable) and _complete(siblings, size)
    others = {d for d in others if d >= max(count, 1) and (d != size if complete else d > size)}
    places: dict[str, tuple[Pointer, ...]] = {
        "n (%)": (stated.source,), "cell": (cell, percentage.source) if apart else (cell,), "n": tuple(o.source for o in (row.n or row.denominator))}
    if confirming:
        places["n confirmed by"] = confirming
    if complete:
        places["categories adding up to n"] = tuple(p.cell for p in siblings)
    inputs: dict[str, object] = {"n" if complete else "max_n": size}
    if others:
        inputs["denominators"] = sorted(others)
    return Declared(N_PERCENT_COMPLETE if complete else N_PERCENT, {**inputs, "binary_data": True}, places)


def _only_the_pair(counted: Verified, percentage: Verified) -> bool:
    """Whether the cell prints the count and its percentage and nothing
    else, or each its own cell."""
    c, p = re.escape(normalise(counted.text)), re.escape(normalise(percentage.text).removesuffix("%").rstrip())
    of = r"(?:\s?(?:/|of|out of)\s?\d[\d., ]*)?"
    text = normalise(counted.context or "")
    if percentage.source != counted.source:
        return bool(re.fullmatch(c + of, text)
                    and re.fullmatch(rf"[(\[]?\s?{p}\s?%?\s?[)\]]?", normalise(percentage.context or "")))
    return bool(re.fullmatch(rf"{c}{of}\s?[(\[,;/ ]\s?{p}\s?%?\s?[)\]]?", text)
                or re.fullmatch(rf"{p}\s?%?\s?[(\[,;/ ]\s?{c}{of}\s?[)\]]?", text))


def _states_n_percent(row: FrequencyRow[Verified], counted: Verified, percentage: Verified, around: TableContext,
                      labels: list[str]) -> Verified | NotDeclared:
    """The nearest place over the cell stating n (%): its row's label or a
    heading, else a header, else the caption or a footnote. A place that
    names another statistic too ("n (%) or mean (SD)") does not say which
    this cell is, so it states nothing. The further off the place, the more
    must not name another statistic between it and the cell. Of two cells,
    the header "%" of the one states it if the other's header is "n"."""
    ranks = {"label": 0, "header": 1, "note": 2}

    def rank(s: Verified) -> str:
        return "note" if s.source.kind != "cell" else "header" if s.header else "label"

    def apart(s: Verified, whole: str) -> bool:
        return (percentage.source != counted.source and s.header and scale_covers(row, s, percentage)
                and bool(_PERCENT_HEADER.fullmatch(whole)) and counted.around is not None
                and any(_COUNT_HEADER.fullmatch(normalise(t)) for t in counted.around.column_headers))

    ambiguous = False
    stating: list[Verified] = []
    for s in row.percentage_scale:
        if s.source == counted.source:
            continue
        whole = normalise(s.context or "")
        if not (apart(s, whole) or scale_covers(row, s, counted) and _N_PERCENT.search(normalise(s.text))
                and _N_PERCENT.search(whole)):
            continue
        if _STATISTIC.search(whole) or _RANGE.search(whole):
            ambiguous = True
            continue
        stating.append(s)
    if not stating:
        return _blocked("no-n-percent", "the place that does names another statistic too" if ambiguous else "")
    best = min(stating, key=lambda s: ranks[rank(s)])
    between = [*around.row_labels]
    if rank(best) != "label":
        between = labels + ([*around.column_headers] if rank(best) == "note" else [])
    if hits := [t for t in between if _STATISTIC.search(t)]:
        return _blocked("other-statistic", repr(hits[0]))
    return best


def _not_its_n(row: FrequencyRow[Verified], cell: CellPointer, around: TableContext, labels: list[str],
               size: int) -> str:
    """Why n is not this cell's group size; empty if nothing speaks against
    it. In the same table it must stand over or in the cell's column, or in
    a label; and the nearest "n = X" printed over the cell (its label, else
    the last heading with one, else the lowest header) must be it."""
    def placed(o: Verified) -> bool:
        if not isinstance(o.source, CellPointer) or o.source.table != cell.table or o.slots is None:
            return True
        _, col, _, colspan = o.slots
        return col <= cell.col < col + colspan or o.row_label or any(r == o.source.row for r, _ in around.headings)

    if not any(placed(o) for o in row.n):
        return "it is printed in another column"
    headings = [ns for _, text in around.headings if (ns := _ns([text]))]
    headers = [ns for text in around.column_headers if (ns := _ns([text]))]
    nearest = _ns(labels) or (headings or headers or [[]])[-1]
    return "" if not nearest or size in nearest else f"the table prints n = {nearest[-1]} over the cell"


def _same_variable(a: FrequencyRow[Verified], b: FrequencyRow[Verified]) -> bool:
    """Whether the extractor lists them as one variable, or two of one name."""
    def names(r: FrequencyRow[Verified]) -> set[str]:
        return {normalise(o.text).casefold() for o in r.variable}

    return a.of == b.of or bool(names(a) & names(b))


def _of_another_number(siblings: list[_Printed], size: int) -> str:
    """Why a variable's percentages look like shares of something other
    than the group's participants (210 lesions in 150 patients); empty if
    they do not. Some of its categories' percentages are of no number up to
    n, and either its counts add up to more than n, or two or more of those
    categories are all of one larger number."""
    known = [(p.count, p.share) for p in siblings if p.count and p.share is not None]
    if len(siblings) < 2:
        return ""
    spans = [_span(c, s) for c, s in known]
    above = [span for span in spans if span[0] > size or span[1] is not None and span[1] < span[0]]
    total = sum(max(p.counts, default=0) for p in siblings)
    if above and total > size:
        return f"its counts add up to {total}, above {size}, and not every percentage is of a number up to {size}"
    if len(above) > 1:
        first = max(lo for lo, _ in above)
        if all(hi is None or first <= hi for _, hi in above):
            return f"{len(above)} of its categories' percentages are of {first}, not of {size}"
    return ""


def _confirms(size: int, others: list[_Printed]) -> tuple[Pointer, ...] | NotDeclared:
    """The other rows of the column whose percentage is of n itself. They
    must single n out: if together they fit a larger number as well (small
    counts in whole percents do), the column may be of that number."""
    fitting = [p for p in others if p.count and p.fits(size)]
    if not fitting:
        return _blocked("n-not-confirmed", f"none fits {size}")
    last = [hi for p in fitting if p.count and p.share and (hi := _span(p.count, p.share)[1]) is not None]
    if not last or min(last) > size:
        return _blocked("n-not-confirmed", f"those that fit {size} fit {size + 1} as well")
    return tuple(p.cell for p in fitting)


_MAX_OTHER_COLUMNS = 8


def _totals(count: int, size: int, cell: CellPointer, table: list[_Printed]) -> set[int] | NotDeclared:
    """What a row percentage or a percentage of the whole sample may be of,
    from the table's columns: the sum of the row's counts over any columns
    with this one (the groups may be nested, or one a total), any one
    column's, and the same of the columns' n. Not declared if another
    column's is not known: the total could be the missing one."""
    columns = sorted({p.cell.col for p in table} - {cell.col})
    if len(columns) > _MAX_OTHER_COLUMNS:
        return _blocked("too-many-groups", str(len(columns) + 1))
    out: set[int] = set()
    counts, ns = {count}, {size}
    for col in columns:
        here = [p for p in table if p.cell.col == col]
        of_row = {c for p in here if p.cell.row == cell.row for c in p.counts}
        of_column = {n for p in here for n in p.ns}
        if not of_row or not of_column:
            return _blocked("total-unknown", f"column {col} of {cell.table} has no {'n' if of_row else 'count'}")
        out |= of_row | {n for n in of_column if n > size}  # a total is no smaller than its part
        counts |= {a + b for a in counts for b in of_row}
        ns |= {a + b for a in ns for b in of_column}
    return out | (counts - {count}) | (ns - {size})


def _whole_sample(record: VerifiedRecord) -> set[int]:
    """Every n printed for the whole sample: a frequency table's or summary
    row's without a group, a comparison's n_total."""
    out: set[int] = set()
    items: list[FrequencyGroup[Verified] | Summary[Verified]] = [
        *(g for t in record.frequency_tables for g in t.groups), *record.summaries]
    for item in items:
        if not item.qualifiers:
            out |= {int(v) for v in printed_values(item, "n")}
    for c in record.comparisons:
        out |= {int(v) for v in printed_values(c, "n_total")}
    return out


_MAX_CATEGORIES = 12  # searched for categories left out (2^k sets)


def _complete(siblings: list[_Printed], size: int) -> bool:
    """Rule 2: whether the variable's categories in this column add up to
    n with nobody missing."""
    known = [(p.count, p.share) for p in siblings if p.count is not None and p.share is not None]
    if not (2 <= len(siblings) == len(known) == len({p.cell.row for p in siblings}) and len(known) <= _MAX_CATEGORIES):
        return False
    if any(not p.row.category or p.row.denominator for p in siblings) or sum(c for c, _ in known) != size:
        return False
    names = [o.context or o.text for p in siblings for o in p.row.category]
    if any(_LEFT_OUT.search(t) for t in names):
        return False
    # The percentages of all but some categories fit the total of those
    # alone: the others were left out of them, whatever they are called.
    for k in range(1, len(known)):
        for kept in combinations(known, k):
            rest = sum(c for c, _ in kept)
            if 0 < rest < size and all(Fraction(c, rest) in s.unusual() or _fits(c, rest, s)
                                       for c, s in kept):
                return False
    return True
