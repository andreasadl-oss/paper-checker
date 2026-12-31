"""DEBIT agrees with R `scrutiny` (release gate, ADR 0007).

tests/fixtures/scrutiny/debit.csv holds DEBIT inputs and scrutiny's
verdicts, generated offline by tests/fixtures/scrutiny/debit.R (see
docs/scrutiny-fixtures.md). R is not needed to run this test.

scrutiny 1.0.0's `debit()` with `formula = "exact"` runs the same test as
`check_debit`: some whole count of ones k in 0..n with k/n in the mean's
interval and an SD in the SD's interval. It is asked, with
`data_type = "integer"`, once per SD denominator (`sd_meaning` "sd_sample",
n - 1, and "sd_pop", n) and under three readings:

    up_or_down  both values rounded (a tie either way)
    trunc       both truncated
    mixed       one rounded and the other truncated, either SD (see the R script)

Our tiers map onto them:

    FEASIBLE          <=>  sample or pop up_or_down TRUE
    UNUSUAL_ROUNDING  <=>  both up_or_down FALSE; a trunc or mixed TRUE
    INFEASIBLE        <=>  all FALSE

and, when FEASIBLE, `formulas` lists "n - 1" exactly when the sample
reading is TRUE and "n" exactly when the population one is.

DEBIT is never NOT_CHECKABLE with the declaration (ADR 0012: an SD above
what any 0/1 data reach always fails).

scrutiny has no reading for a value rounded twice, which is tier 2 here
(ADR 0003), so a row it says FALSE to throughout may be UNUSUAL_ROUNDING.
Those rows are listed (`ROUNDED_TWICE`) with a count that gives both values,
one of them only rounded twice, and the test rounds them. Apart from that, no
row needs an exception.
"""

import csv
from fractions import Fraction
from math import isqrt
from pathlib import Path

import pytest

from dtacheck.checks.debit import check_debit
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import ways_printed

FIXTURE = Path(__file__).parent / "fixtures" / "scrutiny" / "debit.csv"


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


ROWS = _rows()


# (x, sd, n) -> (k, the SD's denominator), and the value rounded twice (the
# other rounded once, or truncated where it says so):
ROUNDED_TWICE = {
    ("1.0", "0.059", "875"): (872, "n - 1"),  # SD .058487 -> .0585 -> .059
    ("0.30", "0.455", "4897"): (1443, "n - 1"),  # mean .29467 -> .295 -> .30; SD .455941 truncated
    ("0.06", "0.26", "4156"): (290, "n - 1"),  # SD .254804 -> .255 -> .26; mean .06978 truncated
    ("0.96", "0.203", "1285"): (1230, "n - 1"),  # SD .202488 -> .2025 -> .203
    ("0.0", "0.178", "984"): (32, "n - 1"),  # SD .177468 -> .1775 -> .178
    ("0.94", "0.3", "1193"): (1116, "n - 1"),  # SD .245821 -> .25 -> .3
    ("0.314", "0.47", "4801"): (1512, "n - 1"),  # SD .464538 -> .465 -> .47; mean .31493 truncated
    ("0.157", "0.37", "2105"): (332, "n - 1"),  # SD .364565 -> .365 -> .37; mean .15772 truncated
    ("0.8", "0.44", "4501"): (3354, "n - 1"),  # mean .74517 -> .75 -> .8
}


def _expected(row: dict[str, str]) -> Tier:
    if "TRUE" in (row["sample_up_or_down"], row["pop_up_or_down"]):
        return Tier.FEASIBLE
    if "TRUE" in (row["sample_trunc"], row["pop_trunc"], row["mixed"]):
        return Tier.UNUSUAL_ROUNDING
    return Tier.UNUSUAL_ROUNDING if (row["x"], row["sd"], row["n"]) in ROUNDED_TWICE else Tier.INFEASIBLE


def test_rows_scrutiny_has_no_reading_for_are_rounded_twice():
    for (x, sd, size), (k, denominator) in ROUNDED_TWICE.items():
        n = int(size)
        variance = Fraction(k * (n - k), n * (n - 1 if denominator == "n - 1" else n))
        root = Fraction(isqrt(int(variance * 10**40)), 10**20)  # to 20 decimals
        ways = ways_printed(Fraction(k, n), x), ways_printed(root, sd)
        assert all(ways) and {"twice"} in ways, x


def test_fixture_covers_every_tier_and_the_book():
    tiers = [_expected(r) for r in ROWS]
    for tier in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.INFEASIBLE):
        assert tiers.count(tier) >= 50, tier
    # Tier 2 through each kind of reading.
    unusual = [r for r, t in zip(ROWS, tiers) if t is Tier.UNUSUAL_ROUNDING]
    assert sum("TRUE" not in (r["sample_trunc"], r["pop_trunc"]) for r in unusual) >= 5
    assert sum("TRUE" in (r["sample_trunc"], r["pop_trunc"]) for r in unusual) >= 5
    # Each SD denominator fits alone somewhere.
    feasible = [r for r, t in zip(ROWS, tiers) if t is Tier.FEASIBLE]
    assert sum(r["pop_up_or_down"] == "FALSE" for r in feasible) >= 20
    assert sum(r["sample_up_or_down"] == "FALSE" for r in feasible) >= 20
    assert sum(r["source"].startswith("Heathers 2025") for r in ROWS) == 38 + 7
    assert len(ROWS) >= 900


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r['x']}-{r['sd']}-n{r['n']}")
def test_agrees_with_scrutiny(row):
    # The printed text keeps its decimals; scrutiny got them as digits_x, digits_sd.
    for value, digits in ((row["x"], row["digits_x"]), (row["sd"], row["digits_sd"])):
        assert (len(value.split(".")[1]) if "." in value else 0) == int(digits)
    r = check_debit(mean=Reported(row["x"]), sd=Reported(row["sd"]), n=int(row["n"]), binary_data=True)
    tier = _expected(row)
    assert r.tier is tier, row
    if tier is Tier.FEASIBLE:
        expected = tuple(f for f, col in (("n - 1", "sample_up_or_down"), ("n", "pop_up_or_down")) if row[col] == "TRUE")
        assert r.formulas == expected, row
