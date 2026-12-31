"""GRIM agrees with R `scrutiny` (release gate, ADR 0007).

tests/fixtures/scrutiny/grim.csv holds GRIM inputs and scrutiny's verdicts,
generated offline by tests/fixtures/scrutiny/grim.R (see
docs/scrutiny-fixtures.md). R is not needed to run this test.

scrutiny is asked twice per row, with `data_type = "integer"`:
`rounding = "up_or_down"` (its default: a tie rounded either way) and
`rounding = "trunc"`. Our tiers map onto the pair:

    FEASIBLE                   <=>  up_or_down TRUE (and testable, below)
    UNUSUAL_ROUNDING           <=>  up_or_down FALSE, trunc TRUE
    INFEASIBLE                 <=>  up_or_down FALSE, trunc FALSE

NOT_CHECKABLE is the one place we read a row differently from scrutiny:
when n * items is at least 10^decimals, every printed mean is possible, so
scrutiny's TRUE is consistent but untested and we say NOT_CHECKABLE. Those
rows are not exceptions to the mapping, and the test pins them down
exactly: NOT_CHECKABLE if and only if n * items >= 10^decimals.

scrutiny has no reading for a value rounded twice, which is tier 2 here
(ADR 0003), so a row it says FALSE to under both readings may be
UNUSUAL_ROUNDING. Those rows are listed (`ROUNDED_TWICE`) with the sum that
gives the mean when rounded twice, and the test rounds it. Apart from that,
no row needs an exception.
"""

import csv
from fractions import Fraction
from pathlib import Path

import pytest

from dtacheck.checks.grim import check_grim
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import ways_printed

FIXTURE = Path(__file__).parent / "fixtures" / "scrutiny" / "grim.csv"


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


ROWS = _rows()


# (x, n) -> the sum: 103/21 = 4.90476 -> 4.905 -> 4.91; 281/43 = 6.53488 -> 6.535 -> 6.54.
ROUNDED_TWICE = {("4.91", "21"): 103, ("6.54", "43"): 281}


def _untestable(row: dict[str, str]) -> bool:
    return int(row["n"]) * int(row["items"]) >= 10 ** int(row["digits_x"])


def _expected(row: dict[str, str]) -> Tier:
    if _untestable(row):
        assert row["up_or_down"] == "TRUE", row  # every mean is possible
        return Tier.NOT_CHECKABLE
    if row["up_or_down"] == "TRUE":
        return Tier.FEASIBLE
    if row["trunc"] == "TRUE":
        return Tier.UNUSUAL_ROUNDING
    return Tier.UNUSUAL_ROUNDING if (row["x"], row["n"]) in ROUNDED_TWICE else Tier.INFEASIBLE


def test_rows_scrutiny_has_no_reading_for_are_rounded_twice():
    for (x, n), k in ROUNDED_TWICE.items():
        assert ways_printed(Fraction(k, int(n)), x) == {"twice"}, x


def test_fixture_covers_every_tier_and_the_book():
    # Most rows must actually test something; each tier needs real coverage.
    tiers = [_expected(r) for r in ROWS]
    assert tiers.count(Tier.NOT_CHECKABLE) < len(ROWS) / 4
    for tier in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.INFEASIBLE):
        assert tiers.count(tier) >= 20, tier
    assert sum(r["source"].startswith("Heathers 2025") for r in ROWS) == 10
    assert len(ROWS) >= 600


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r['x']}-n{r['n']}-i{r['items']}")
def test_agrees_with_scrutiny(row):
    # The printed text keeps its decimals; scrutiny got them as digits_x.
    x = row["x"]
    decimals = len(x.split(".")[1]) if "." in x else 0
    assert decimals == int(row["digits_x"])
    r = check_grim(mean=Reported(x), n=int(row["n"]), items=int(row["items"]), integer_data=True)
    assert r.tier is _expected(row), row
