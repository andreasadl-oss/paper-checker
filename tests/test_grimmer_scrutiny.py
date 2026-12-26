"""GRIMMER agrees with R `scrutiny` (release gate, ADR 0007).

tests/fixtures/scrutiny/grimmer.csv holds GRIMMER inputs and scrutiny's
verdicts, generated offline by tests/fixtures/scrutiny/grimmer.R (see
docs/scrutiny-fixtures.md). R is not needed to run this test.

scrutiny 1.0.0's `grimmer()` runs the same tests as `check_grimmer`: GRIM on
the mean, every whole sum the mean allows, a whole sum of squares in the
SD's interval, at or above the least that n whole numbers with that sum can
have, with its parity, and (n <= 4) one they reach. It is asked, with
`data_type = "integer"`, about three readings:

    up_or_down  both values rounded (a tie either way)
    trunc       both truncated
    mixed       one rounded and the other truncated (see the R script)

Our tiers map onto them:

    FEASIBLE          <=>  up_or_down TRUE (and testable, below)
    UNUSUAL_ROUNDING  <=>  up_or_down FALSE, trunc or mixed TRUE
    INFEASIBLE        <=>  all three FALSE

NOT_CHECKABLE is the one place we read a row differently from scrutiny
(ADR 0012): when neither value could have failed, scrutiny's TRUE is
consistent but untested. The test pins that condition down exactly: the
mean cannot fail when n × items >= 10^digits_x; the SD cannot when its
interval [lo, hi] (lo at least 0) starts at or above the least sum of
squares for every sum S the mean allows, (n - 1) k² lo² >= r (n - r) / n
with r = S mod n, and is wide enough: a sum-of-squares range
(n - 1) k² (hi² - lo²) at least 2 long for n >= 5 and 4 long for n = 4;
for n = 2, hi - lo at least √2/k, or half that when the mean allows sums
of both parities; never for n = 3.

scrutiny has no reading for a value rounded twice, which is tier 2 here
(ADR 0003), so a row it says FALSE to under all three may be
UNUSUAL_ROUNDING. Those rows are listed (`ROUNDED_TWICE`) with a sum and a
sum of squares that give both values, one of them only rounded twice, and
the test rounds them. Apart from that, no row needs an exception.
"""

import csv
from fractions import Fraction
from math import ceil, floor, isqrt
from pathlib import Path

import pytest

from dtacheck.checks.grimmer import check_grimmer
from dtacheck.reported import Reported
from dtacheck.result import Tier
from rounding import ways_printed

FIXTURE = Path(__file__).parent / "fixtures" / "scrutiny" / "grimmer.csv"


def _rows() -> list[dict[str, str]]:
    with FIXTURE.open(encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


ROWS = _rows()


# (x, sd, n, items) -> (S, Q), and the value rounded twice:
ROUNDED_TWICE = {
    ("3.423", "0.45", "89", "5"): (1523, 26499),  # mean 3.42247 -> 3.4225 -> 3.423 (halves up); SD .44562
    ("4.66", "1.69", "55", "1"): (256, 1346),  # mean 4.65455 -> 4.655 -> 4.66; SD 1.69113
    ("4.854", "1.19", "48", "1"): (233, 1197),  # SD 1.18483 -> 1.185 -> 1.19; mean 4.85417
    ("2.50", "1.92", "4", "1"): (10, 36),  # SD 1.91485 -> 1.915 -> 1.92; mean 2.5
}


def _untestable(row: dict[str, str]) -> bool:
    n, items = int(row["n"]), int(row["items"])
    n_values, scale = n * items, (n - 1) * items * items
    x, u_x = Fraction(row["x"]), Fraction(1, 10 ** int(row["digits_x"]))
    if n_values * u_x < 1:
        return False  # the mean can fail
    sd, u_sd = Fraction(row["sd"]), Fraction(1, 10 ** int(row["digits_sd"]))
    lo, hi = max(sd - u_sd / 2, Fraction(0)), sd + u_sd / 2
    sums = range(ceil((x - u_x / 2) * n_values), floor((x + u_x / 2) * n_values) + 1)
    if any(scale * lo * lo < Fraction((s % n) * (n - s % n), n) for s in sums):
        return False  # below the least sum of squares, the SD can fail
    if n == 2:  # achievable SDs step by √2/k, or half that with sums of both parities
        step_squared = Fraction(1, 2 * items * items) if len(sums) > 1 else Fraction(2, items * items)
        return (hi - lo) ** 2 >= step_squared
    if n == 3:
        return False
    return scale * (hi * hi - lo * lo) >= (4 if n == 4 else 2)


def _expected(row: dict[str, str]) -> Tier:
    if _untestable(row):
        assert row["up_or_down"] == "TRUE", row  # every such pair is possible
        return Tier.NOT_CHECKABLE
    if row["up_or_down"] == "TRUE":
        return Tier.FEASIBLE
    if "TRUE" in (row["trunc"], row["mixed"]):
        return Tier.UNUSUAL_ROUNDING
    if (row["x"], row["sd"], row["n"], row["items"]) in ROUNDED_TWICE:
        return Tier.UNUSUAL_ROUNDING
    return Tier.INFEASIBLE


def test_rows_scrutiny_has_no_reading_for_are_rounded_twice():
    for (x, sd, n, items), (s, q) in ROUNDED_TWICE.items():
        size, k = int(n), int(items)
        variance = Fraction(q * size - s * s, size * (size - 1) * k * k)
        root = Fraction(isqrt(int(variance * 10**40)), 10**20)  # to 20 decimals
        ways = ways_printed(Fraction(s, size * k), x), ways_printed(root, sd)
        assert all(ways) and {"twice"} in ways, x


def test_fixture_covers_every_tier_and_the_book():
    tiers = [_expected(r) for r in ROWS]
    assert tiers.count(Tier.NOT_CHECKABLE) < len(ROWS) / 4
    for tier in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING, Tier.INFEASIBLE, Tier.NOT_CHECKABLE):
        assert tiers.count(tier) >= 20, tier
    # Tier 2 through each kind of reading, and n <= 4 on both sides.
    unusual = [r for r, t in zip(ROWS, tiers) if t is Tier.UNUSUAL_ROUNDING]
    assert sum(r["trunc"] == "FALSE" for r in unusual) >= 5
    assert sum(r["trunc"] == "TRUE" for r in unusual) >= 5
    small = [t for r, t in zip(ROWS, tiers) if int(r["n"]) <= 4]
    assert small.count(Tier.FEASIBLE) >= 10 and small.count(Tier.INFEASIBLE) >= 10
    assert sum(r["source"].startswith("Heathers 2025") for r in ROWS) == 2
    assert len(ROWS) >= 600


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r['x']}-{r['sd']}-n{r['n']}-i{r['items']}")
def test_agrees_with_scrutiny(row):
    # The printed text keeps its decimals; scrutiny got them as digits_x, digits_sd.
    for value, digits in ((row["x"], row["digits_x"]), (row["sd"], row["digits_sd"])):
        assert (len(value.split(".")[1]) if "." in value else 0) == int(digits)
    r = check_grimmer(
        mean=Reported(row["x"]), sd=Reported(row["sd"]), n=int(row["n"]), items=int(row["items"]),
        integer_data=True,
    )
    assert r.tier is _expected(row), row
