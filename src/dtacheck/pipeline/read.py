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
  an input error, never a guess.

Then the provenance check's `normalise` (whitespace, minus signs, `87 %`
-> `87%`), so the occurrences of a field compare as the provenance check
matched them.
"""

from __future__ import annotations

import re
from typing import Literal, Sequence

from dtacheck.errors import InputError
from dtacheck.reported import Reported
from dtacheck.schema.provenance import normalise

__all__ = ["Kind", "agree", "read"]

Kind = Literal["count", "proportion"]

_MIDDLE_DOT = re.compile(r"(?<=\d)\u00b7(?=\d)")
_COMMA = re.compile(r"(?<=\d),(?=\d)")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


def read(printed: str, kind: Kind) -> str:
    """The printed string as a check reads it: decimal marks and thousands
    separators converted by `kind`, then normalised. An input error if the
    result is not one number of that kind."""
    text = _MIDDLE_DOT.sub(".", printed)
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
    text = normalise(_COMMA.sub(".", text))
    Reported(text)  # an input error unless it is one printed number
    return text


def agree(values: Sequence[str]) -> str | None:
    """The one value a field's occurrences give, each already `read`, or
    None if they differ ("occurrences differ"). Provisional: the same string
    only, so "86%" and "86.0%" differ. Rounding-aware agreement is #63,
    which replaces this function."""
    distinct = set(values)
    return values[0] if len(distinct) == 1 else None
