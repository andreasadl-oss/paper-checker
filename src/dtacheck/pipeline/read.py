"""Printed strings as check inputs (issue #46).

The paper record keeps every string as printed (docs/paper-record.md). A
check reads `.` as its only decimal mark and no thousands separator, so
before a call the mapper converts each occurrence by the kind of its field
(decided on #46):

- a middle dot `·` between digits is always a decimal point;
- in a proportion field (a metric, percentage or CI limit), a comma between
  digits is a decimal point (`87,5%` -> `87.5%`);
- in a count field (n, TP/FP/FN/TN), a comma followed by exactly three
  digits is a thousands separator (`1,234` -> `1234`); any other comma is
  an input error, never a guess;
- in a measure field (a summary's mean, SD, median, quartile, minimum or
  maximum, issue #67), a comma is a thousands separator if the value also
  has a decimal point or has two or more commas (`1,234.5`, `1,234,567`),
  each then followed by exactly three digits; else a decimal comma
  (`12,5`), unless it is followed by exactly three digits (`1,234`), which
  could be either: an input error, never a guess. A measure is on no
  proportion scale: it is read as printed, `%` or not, and nothing is
  guessed. A test statistic (t, F, chi2, Z, Q, r; issue #68) is read as a
  measure, as are a regression row's coefficient, SE, CI limits and
  statistic (issue #69);
- a p (issue #68) as `ReportedP` reads it ("p = .032", "< .001", "n.s."),
  a comma between digits a decimal point (`0,032`);
- a sidedness (issue #68) as the side it states: "two-sided" for "two-
  sided", "two-tailed", "2-sided"; "one-sided" for "one-sided",
  "one-tailed", "1-tailed"; anything else (both, or neither) is an input
  error. No direction is read: a "greater"/"less" stated against a group
  order would need the order, so v1 never passes one.

- a df where a check takes one with decimals (Welch's, issue #79): a comma
  followed by exactly three digits separates thousands, any other is a
  decimal comma (`57,4`). Elsewhere a df is a count.

Then the provenance check's `normalise` (whitespace, minus signs, `87 %`
-> `87%`), so the occurrences of a field compare as the provenance check
matched them.

Then whether the occurrences of a field agree (`agree`, #63), and which one
the mapper uses when they do (`most_precise`), each occurrence on its
decided scale (#66): its own `%` sign; else a stated percent (a header
"Sensitivity (%)", passed as `stated`); else the guess from the values
printed with neither. A value up to 1 printed without "%" under a stated
percent is a contradiction (`scale_contradicted`): an input error, never
resolved, since it could be a proportion or a small percentage.
"""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Literal, Sequence

from dtacheck.errors import InputError
from dtacheck.reported import Interval, Reported, ReportedP
from dtacheck.schema.provenance import normalise
from dtacheck.schema.record import Kind

__all__ = ["Kind", "Verdict", "agree", "decided", "most_precise", "read", "scale_contradicted"]

Verdict = Literal["agree", "disagree", "undecidable"]

_MIDDLE_DOT = re.compile(r"(?<=\d)\u00b7(?=\d)")
_COMMA = re.compile(r"(?<=\d),(?=\d)")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_TWO_SIDED = re.compile(r"(?i)\b(?:two|2)[\s-]*(?:sided|tailed)")
_ONE_SIDED = re.compile(r"(?i)\b(?:one|1)[\s-]*(?:sided|tailed)")


def read(printed: str, kind: Kind) -> str:
    """The printed string as a check reads it: decimal marks and thousands
    separators converted by `kind`, then normalised. An input error if the
    result is not one number of that kind."""
    if kind == "sidedness":
        return _sidedness(printed)
    text = _MIDDLE_DOT.sub(".", printed)
    if kind == "p":
        text = normalise(_COMMA.sub(".", text))
        ReportedP(text)  # an input error unless it is a p as a paper prints one
        return text
    if kind == "count":
        text = _THOUSANDS.sub("", text)
        if "," in text:
            raise InputError(
                f"count {printed!r}: a comma in a count must separate thousands "
                "(followed by exactly three digits)"
            )
        text = normalise(text)
        if not text.isdigit():
            raise InputError(f"count {printed!r} is not a whole number")
        return text
    if kind == "df":
        text = _THOUSANDS.sub("", text)
    if kind == "measure":
        text = _measure_commas(printed, text)
    text = normalise(_COMMA.sub(".", text))
    Reported(text)  # an input error unless it is one printed number
    return text


def _sidedness(printed: str) -> str:
    text = normalise(printed)
    two, one = bool(_TWO_SIDED.search(text)), bool(_ONE_SIDED.search(text))
    if two == one:
        raise InputError(f"sidedness {printed!r} states {'both' if two else 'neither'} two-sided and one-sided")
    return "two-sided" if two else "one-sided"


def _measure_commas(printed: str, text: str) -> str:
    """A measure's commas: thousands separators removed, a decimal comma
    left (for the proportion rule to turn into a point)."""
    commas = len(_COMMA.findall(text))
    if not commas:
        return text
    if "." in text or commas > 1:
        stripped = _THOUSANDS.sub("", text)
        if "," in stripped:
            raise InputError(f"{printed!r}: a comma beside a decimal point, or one of several, must separate "
                             "thousands (followed by exactly three digits)")
        return stripped
    if _THOUSANDS.search(text):
        raise InputError(f"{printed!r}: a comma followed by exactly three digits may be a thousands separator "
                         "or a decimal comma; not guessed")
    return text


def decided(values: Sequence[str], stated: Sequence[bool] | None) -> list[str]:
    """Each value (already `read`) with its stated percent written on as the
    sign a check reads: "86" under "Sensitivity (%)" -> "86%". A value with
    its own sign, or with no stated scale, is left as it is."""
    if stated is None:
        return list(values)
    assert len(stated) == len(values)
    return [v + "%" if s and not v.endswith("%") else v for v, s in zip(values, stated)]


def _intervals(values: Sequence[str], kind: Kind) -> list[Interval] | None:
    """The true values each occurrence (already `read`) stands for, on one
    scale, or None if no one scale reads them all.

    A count is a whole number: exactly itself. A p (#68) stands for the
    values its claim allows (`ReportedP.conventional()`: "< .05" is [0,
    .05]), so "< .05" and "= .032" agree; a sidedness is equal or not. A
    measure (#67) is read on
    the scale printed: values with and without `%` are undecidable. A
    proportion field is read as
    `Reported.conventional()` reads it, on the scale the mapper's per-call
    rule (mapper.py, `_percent`) gives: a value with `%` is a percentage by
    its sign; values without it are percentages if all are above 1 (a
    proportion is at most 1) and proportions if all are at most 1. A mix is
    undecidable here, as it is an input error in a call.
    """
    if kind == "count":
        return [Interval(Fraction(int(v)), Fraction(int(v))) for v in values]
    if kind == "p":  # the p values the printed claim allows (#68)
        return [ReportedP(v).conventional() for v in values]
    if kind == "sidedness":  # two or one: equal, or not (#68)
        return [Interval(Fraction(v == "two-sided"), Fraction(v == "two-sided")) for v in values]
    if kind in ("measure", "df"):  # on the scale printed; nothing guessed (#67)
        if len({v.endswith("%") for v in values}) > 1:
            return None
        return [Reported(v).conventional() for v in values]
    bare = [v for v in values if not v.endswith("%")]
    above = [v for v in bare if Reported(v).exact().lo > 1]
    if above and len(above) < len(bare):
        return None
    return [Reported(v, percent=bool(above)).conventional() for v in values]


def agree(values: Sequence[str], kind: Kind, stated: Sequence[bool] | None = None) -> Verdict:
    """Whether a field's occurrences, each already `read`, agree (#63).
    `stated[k]`: occurrence k is covered by a verified stated percent (#66),
    and is read as a percentage, as if printed with "%"; the guess reads
    only the values with neither.

    Two printed values agree if some true value is consistent with both:
    their rounding intervals (`Reported.conventional()`, on one scale; see
    `_intervals`) overlap. Counts therefore agree only if equal. A field's
    occurrences agree if every pair does (for intervals on a line, that is
    one true value consistent with all of them). If no one scale reads them
    all ("86" and "0.86", both printed without `%`), "undecidable".

    **The boundary.** `conventional()` is closed at both ends, so "86" and
    "87%" ([85.5, 86.5] and [86.5, 87.5]) share the single point 86.5. Here
    that is *not* agreement: they disagree. `reported.py` closes the ends so
    that a check never flags an ambiguity (an exact half may have been
    rounded either way). Agreement works the other way round: it merges
    occurrences into one call and so skips the variant rule, which runs
    each value and never flags unless all do. So the safe reading of an
    exact half here is "disagree", and the intervals must share more than
    one point. Two values printed at the same precision that differ (86%,
    87%) then never agree, however rounded.
    """
    intervals = _intervals(decided(values, stated), kind)
    if intervals is None:
        return "undecidable"
    if kind in ("count", "sidedness"):
        return "agree" if len({i.lo for i in intervals}) == 1 else "disagree"
    lo, hi = max(i.lo for i in intervals), min(i.hi for i in intervals)
    return "agree" if lo < hi or len(intervals) == 1 else "disagree"


def most_precise(values: Sequence[str], kind: Kind, cells: Sequence[bool],
                 stated: Sequence[bool] | None = None) -> int:
    """The index of the occurrence to use for a field whose occurrences
    `agree`: the most precise (the most decimals on one scale, i.e. the
    narrowest interval: "0.861" is 86.1%, a decimal more than "86%"); among
    equally precise ones, the first printed in a table cell (`cells`), else
    the first printed. `stated` as for `agree`."""
    intervals = _intervals(decided(values, stated), kind)
    assert intervals is not None, "the occurrences must agree"
    widths = [i.hi - i.lo for i in intervals]
    best = min(widths)
    tied = [k for k, w in enumerate(widths) if w == best]
    return next((k for k in tied if cells[k]), tied[0])


def scale_contradicted(values: Sequence[str], stated: Sequence[bool]) -> bool:
    """Whether a proportion field's stated percent is contradicted (#66,
    decided 2026-12-23): some value covered by it (`stated`) is printed
    without its own "%" and is at most 1. It could be a proportion or a small
    percentage ("0.86" under "Sensitivity (%)", "0.8" under "Prevalence
    (%)"), so it is an input error, never resolved, alone or beside other
    places; so is "1.00" (all of them, or 1%; decided 2026-12-31). A value above 1 under "%" is a percentage ("86" -> 86%); a
    value with its own sign is read by it ("0.86%")."""
    return any(s and not v.endswith("%") and Reported(v).exact().lo <= 1 for v, s in zip(values, stated))
