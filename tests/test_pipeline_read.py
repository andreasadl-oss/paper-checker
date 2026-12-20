"""Reading a printed string for a check call (issue #46).

The paper record keeps every string as printed; the mapper converts decimal
marks and thousands separators by the field's kind before a check sees it
(decided on #46):

- a middle dot between digits is always a decimal point;
- in proportion, percentage and CI fields ("proportion"), a comma between
  digits is a decimal point;
- in count fields, a comma followed by exactly three digits is a thousands
  separator, and any other comma is an input error, never a guess.

Then #43's `normalise` (whitespace, minus signs, "87 %" -> "87%"). Expected
values are worked out by hand from those rules.
"""

import pytest

from dtacheck.errors import InputError
from dtacheck.pipeline.read import agree, read


@pytest.mark.parametrize("printed, kind, value", [
    ("0,87", "proportion", "0.87"),
    ("87·5%", "proportion", "87.5%"),
    ("0·85", "proportion", "0.85"),
    ("87,5 %", "proportion", "87.5%"),       # comma decimal, then the space before % goes
    ("87.0%", "proportion", "87.0%"),
    (".87", "proportion", ".87"),
    ("\u22120.5", "proportion", "-0.5"),      # a minus sign reads as "-"
    ("1,234", "count", "1234"),
    ("1,234,567", "count", "1234567"),
    ("50", "count", "50"),
    (" 90 ", "count", "90"),
])
def test_read(printed, kind, value):
    assert read(printed, kind) == value


@pytest.mark.parametrize("printed, kind", [
    ("1,23", "count"),        # a comma not followed by exactly three digits
    ("12,3456", "count"),
    ("1,2345", "count"),
    ("50,", "count"),
    ("1·5", "count"),         # a decimal count is no count
    ("87%", "count"),
    ("0.87 (0.80-0.92)", "proportion"),  # not one printed number
    ("n/a", "proportion"),
])
def test_read_refuses(printed, kind):
    with pytest.raises(InputError):
        read(printed, kind)


# The provisional rule for a field with several occurrences (#63 replaces
# it): one value if every occurrence reads the same, else none.
def test_agree_same_value():
    assert agree(["0.85", "0.85"]) == "0.85"


def test_agree_one_occurrence():
    assert agree(["86.0%"]) == "86.0%"


def test_agree_differ_even_if_rounding_agrees():
    assert agree(["86.0%", "86%"]) is None  # rounding-aware agreement is #63
