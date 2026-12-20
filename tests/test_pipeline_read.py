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
from dtacheck.pipeline.read import agree, most_precise, read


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


# Agreement between the occurrences of one field (#63). Each printed value
# stands for the interval of true values that round to it
# (`Reported.conventional()`), on one scale: "%" makes a percentage; values
# printed without it are percentages if all are above 1, proportions if
# all are at most 1, and undecidable if mixed (the mapper's per-call
# rule). Two occurrences agree if their intervals share more than one
# point. Intervals below are worked by hand, on the percentage scale.

@pytest.mark.parametrize("values, verdict", [
    (["86%", "86.0%"], "agree"),        # [85.5, 86.5] and [85.95, 86.05]
    (["86%", "0.86"], "agree"),         # [85.5, 86.5] and 0.86 a proportion: [85.5, 86.5]
    (["86%", "0.861"], "agree"),        # [85.5, 86.5] and [86.05, 86.15]
    (["86", "87%"], "disagree"),        # [85.5, 86.5] and [86.5, 87.5]: they touch at 86.5 only
    (["86%", "87%"], "disagree"),       # the same intervals
    (["86%", "86.5%"], "agree"),        # [85.5, 86.5] and [86.45, 86.55] share [86.45, 86.5]
    (["86.0", "86%", "0.86"], "undecidable"),  # 86.0 above 1, 0.86 at most 1, both without %
    (["86", "0.86"], "undecidable"),
    (["86.0%"], "agree"),               # one occurrence agrees with itself
])
def test_agree_proportion(values, verdict):
    assert agree(values, "proportion") == verdict


@pytest.mark.parametrize("printed, verdict", [
    (["40", "40"], "agree"),
    (["40", "41"], "disagree"),         # counts are whole numbers: equal or not
    (["1,234", "1234"], "agree"),       # after the thousands rule both read 1234
])
def test_agree_count(printed, verdict):
    assert agree([read(p, "count") for p in printed], "count") == verdict


@pytest.mark.parametrize("values, cells, chosen", [
    (["86%", "86.0"], [False, True], 1),        # 86.0 has a decimal more
    (["86.0%", "86%"], [False, True], 0),       # the text's 86.0% is the more precise
    (["86%", "0.861"], [True, False], 1),       # 0.861 is 86.1%: a decimal more than 86%
    (["86%", "0.86"], [False, True], 1),        # 86% and 0.86 are equally precise: the cell
    (["86%", "86%"], [False, False], 0),        # no cell: the first printed
])
def test_most_precise(values, cells, chosen):
    assert most_precise(values, "proportion", cells) == chosen


# Measures (issue #67): a Table 1 statistic (mean, SD, median, quartile,
# minimum, maximum) is any number, on no proportion scale. A comma there is
# a decimal comma ("12,5") or a thousands separator ("1,234.5"); "1,234"
# alone could be either, so it is an input error, never a guess. Two or
# more commas can only separate thousands.

@pytest.mark.parametrize("printed, value", [
    ("12,5", "12.5"),
    ("34·0", "34.0"),
    ("1,234.5", "1234.5"),
    ("1,234,567", "1234567"),
    ("\u22123.2", "-3.2"),
    ("6.5%", "6.5%"),
    ("0,25", "0.25"),
    ("1234", "1234"),
])
def test_read_measure(printed, value):
    assert read(printed, "measure") == value


@pytest.mark.parametrize("printed", ["1,234", "12,3,4", "1,23.5", "34 (28-40)", "n/a"])
def test_read_measure_refuses(printed):
    with pytest.raises(InputError):
        read(printed, "measure")


# Measures agree as proportions do (intervals sharing more than one point),
# on the scale printed: no guess, so "6.5%" and "6.5" are undecidable.
@pytest.mark.parametrize("values, verdict", [
    (["34.0", "34"], "agree"),          # [33.95, 34.05] inside [33.5, 34.5]
    (["6.5", "6.6"], "disagree"),       # [6.45, 6.55] and [6.55, 6.65] touch at 6.55 only
    (["0.86", "86"], "disagree"),       # no scale is guessed: 0.86 is not 86
    (["6.5%", "6.5"], "undecidable"),
])
def test_agree_measure(values, verdict):
    assert agree(values, "measure") == verdict


def test_most_precise_measure():
    assert most_precise(["34", "34.0"], "measure", [False, True]) == 1
