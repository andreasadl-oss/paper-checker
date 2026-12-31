"""GRIM on percentages agrees with R `scrutiny` (release gate, ADR 0007).

tests/fixtures/scrutiny/grim_percentage.csv holds percentages (and, as the
book enters them, proportions), n, and scrutiny's verdicts, generated
offline by tests/fixtures/scrutiny/grim_percentage.R (see
docs/scrutiny-fixtures.md). R is not needed to run this test.

scrutiny is asked twice per row, with `data_type = "integer"`, one item,
and `x_meaning = "percentage"` for a value printed with "%":
`rounding = "up_or_down"` (a tie rounded either way) and
`rounding = "trunc"`. Our tiers map onto the pair exactly as for GRIM
(tests/test_grim_scrutiny.py):

    FEASIBLE                   <=>  up_or_down TRUE (and testable, below)
    UNUSUAL_ROUNDING           <=>  up_or_down FALSE, trunc TRUE
    INFEASIBLE                 <=>  up_or_down FALSE, trunc FALSE

NOT_CHECKABLE if and only if n >= 10^decimals, the decimals counted on the
proportion scale ("49.1%" has 3): every printed value is possible there,
so scrutiny's TRUE is untested (ADR 0012). As for GRIM, a value rounded
twice is tier 2 here (ADR 0003) and FALSE in scrutiny: those rows are listed
(`ROUNDED_TWICE`) with the count that gives them. No other row needs an
exception.

The book's search over n = 1..161 (p. 24) is also checked through max_n:
the n we list are exactly the rows where scrutiny says TRUE.
"""

import csv
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

import pytest

from dtacheck.checks.grim_percentage import check_grim_percentage
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import ways_printed

FIXTURE = Path(__file__).parent / "fixtures" / "scrutiny" / "grim_percentage.csv"


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


ROWS = _rows()


# (x, n) -> the count, e.g. 26/161 = .16149 -> .1615 -> .162 and 22/37 = 59.459% -> 59.5% -> 60%.
ROUNDED_TWICE = {
    ("0.162", "161"): 26, ("0.174", "98"): 17, ("40.5%", "314"): 127, ("81.1%", "248"): 201,
    ("60%", "37"): 22, ("39%", "26"): 10, ("95.39%", "325"): 310, ("79.0%", "19"): 15,
}


def _proportion_decimals(row: dict[str, str]) -> int:
    return int(row["digits_x"]) + (2 if row["x"].endswith("%") else 0)


def _expected(row: dict[str, str]) -> Tier:
    if int(row["n"]) >= 10 ** _proportion_decimals(row):
        assert row["up_or_down"] == "TRUE", row  # every value is possible
        return Tier.NOT_CHECKABLE
    if row["up_or_down"] == "TRUE":
        return Tier.FEASIBLE
    if row["trunc"] == "TRUE":
        return Tier.UNUSUAL_ROUNDING
    return Tier.UNUSUAL_ROUNDING if (row["x"], row["n"]) in ROUNDED_TWICE else Tier.INFEASIBLE


def test_rows_scrutiny_has_no_reading_for_are_rounded_twice():
    for (x, n), k in ROUNDED_TWICE.items():
        share = Fraction(k, int(n)) * (100 if x.endswith("%") else 1)
        assert ways_printed(share, x.rstrip("%")) == {"twice"}, x


def test_fixture_covers_every_tier_and_the_book():
    tiers = [_expected(r) for r in ROWS]
    assert tiers.count(Tier.NOT_CHECKABLE) < len(ROWS) / 4
    for tier in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.INFEASIBLE):
        assert tiers.count(tier) >= 20, tier
    assert sum(r["source"].startswith("Heathers 2025") for r in ROWS) == 6 + 3 * 161
    assert sum(r["x"].endswith("%") for r in ROWS) >= 300
    assert len(ROWS) >= 1000


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r['x']}-n{r['n']}")
def test_agrees_with_scrutiny(row):
    # The printed text keeps its decimals; scrutiny got them as digits_x.
    x = row["x"].rstrip("%")
    assert (len(x.split(".")[1]) if "." in x else 0) == int(row["digits_x"])
    r = check_grim_percentage(percentage=Reported(row["x"]), n=int(row["n"]), binary_data=True)
    assert r.tier is _expected(row), row


def test_book_search_over_n_agrees_with_scrutiny():
    true_ns: dict[str, list[int]] = defaultdict(list)
    for row in ROWS:
        if row["source"] == "Heathers 2025 §4.4.2 p. 24 (n = 1..161)" and row["up_or_down"] == "TRUE":
            true_ns[row["x"]].append(int(row["n"]))
    assert set(true_ns) == {"0.491", "0.162", "0.174"}
    for x, ns in true_ns.items():
        assert check_grim_percentage(percentage=Reported(x), max_n=161, binary_data=True).ns == tuple(ns), x
