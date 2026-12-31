"""Tests for the cutoff table (catalogue A4, a DTA addition).

A table of sensitivity and specificity at several cutoffs of one index test,
on the same patients. Moving the cutoff towards stricter positivity can only
move patients from test-positive to test-negative, so TP can only fall (or
stay) and TN only rise (or stay). Each row is a 2x2 table, so `two-by-two`
gives the (TP, TN) it allows; the table is flagged only if no choice of one
table per row is monotone. Rows are entered loosest cutoff first.

The rule for each example: a printed sensitivity s with unit u allows the TP
with TP / n_pos in [s - u/2, s + u/2] (closed); a specificity likewise for TN.

Invented examples (ADR 0010); the book has no cutoff tables.
"""

import pytest

from dtacheck.checks.cutoff_table import check_cutoff_table
from dtacheck.errors import InputError
from dtacheck.reported import CutoffRow, Reported
from dtacheck.result import Tier


def row(
    cutoff: str, sensitivity: str | None = None, specificity: str | None = None, **more: str | int
) -> CutoffRow:
    cells = {k: v for k, v in more.items() if k in ("tp", "fp", "fn", "tn")}
    metrics = {"sensitivity": sensitivity, "specificity": specificity, **more}
    return CutoffRow(
        cutoff,
        {k: Reported(v) for k, v in metrics.items() if v is not None and k not in cells},  # type: ignore[arg-type]
        cells,  # type: ignore[arg-type]
    )


def table(*rows: CutoffRow, **sizes):
    sizes = sizes or {"n_pos": 40, "n_neg": 60}
    return check_cutoff_table(rows=list(rows), **sizes)


# n_pos = 40, n_neg = 60. At one decimal with n_pos = 40, each sensitivity fits one
# count: the unit 0.001 × 40 = 0.04 < 1/40's step.
#   90.0% → [.8995, .9005] × 40 = [35.98, 36.02]: TP 36
#   85.0% → [33.98, 34.02]: TP 34
#   87.5% → [34.98, 35.02]: TP 35
#   82.5% → [32.98, 33.02]: TP 33
#   50.0% → [.4995, .5005] × 60 = [29.97, 30.03]: TN 30
#   66.7% → [.6665, .6675] × 60 = [39.99, 40.05]: TN 40
#   80.0% → [47.97, 48.03]: TN 48
LOOSE = row("≥ 5", "90.0%", "50.0%")  # TP 36, TN 30
MIDDLE = row("≥ 6", "85.0%", "66.7%")  # TP 34, TN 40
RISES = row("≥ 7", "87.5%", "80.0%")  # TP 35, TN 48
FALLS = row("≥ 7", "82.5%", "80.0%")  # TP 33, TN 48


# TP 36, 34, 35: TP rises from 34 to 35 at a stricter cutoff. INFEASIBLE, rows 2 and 3.
def test_tp_rising_at_stricter_cutoff_is_infeasible():
    r = table(LOOSE, MIDDLE, RISES)
    assert r.tier is Tier.INFEASIBLE
    assert r.inputs_tested == ("rows",)
    assert r.conflicts == ("rows 2 (≥ 6) and 3 (≥ 7): TP 34 at row 2 but 35 at row 3; TP cannot rise",)
    assert "rows 2 (≥ 6) and 3 (≥ 7)" in r.explanation
    assert r.notes == ()  # reversed, TP 35, 34, 36 rises too: no note


# TP 36, 34, 33 and TN 30, 40, 48: monotone. FEASIBLE, with the chain as evidence.
def test_monotone_table_is_feasible():
    r = table(LOOSE, MIDDLE, FALLS)
    assert r.tier is Tier.FEASIBLE
    assert r.witnesses == ("≥ 5: TP=36 TN=30", "≥ 6: TP=34 TN=40", "≥ 7: TP=33 TN=48")
    assert r.conflicts == ()


# The FEASIBLE table entered strictest first: TP 33, 34, 36 rises. INFEASIBLE, and
# since the rows reversed fit, the note fits-reversed-order (the tier stands).
def test_reversed_entry_is_flagged_with_note():
    r = table(FALLS, MIDDLE, LOOSE)
    assert r.tier is Tier.INFEASIBLE
    assert [n.code for n in r.notes] == ["fits-reversed-order"]
    assert "strictest" in r.notes[0].text


# n_pos = 7: "85.7%" is [.8565, .8575] × 7 = [5.9955, 6.0025]: TP 6; "86%" is
# [.855, .865] × 7 = [5.985, 6.055]: TP 6. The printed sensitivity rises, but both are
# 6/7 = 85.714...%. n_neg = 10: "50%" TN 5, "60%" TN 6. FEASIBLE.
def test_rise_only_through_rounding_is_feasible():
    r = table(row("> 1", "85.7%", "50%"), row("> 2", "86%", "60%"), n_pos=7, n_neg=10)
    assert r.tier is Tier.FEASIBLE
    assert r.witnesses == ("> 1: TP=6 TN=5", "> 2: TP=6 TN=6")


# Equal counts in neighbouring rows are fine (monotone, not strictly).
def test_equal_rows_are_feasible():
    assert table(MIDDLE, MIDDLE).tier is Tier.FEASIBLE


# TN falling is flagged too: TN 40 then 30.
def test_tn_falling_is_infeasible():
    r = table(MIDDLE, row("≥ 7", "82.5%", "50.0%"))
    assert r.tier is Tier.INFEASIBLE
    assert r.conflicts == ("rows 1 (≥ 6) and 2 (≥ 7): TN 40 at row 1 but 30 at row 2; TN cannot fall",)


# --- n_total and prevalence ------------------------------------------------------------
# n_total = 100, prevalence "40%" ([.395, .405] × 100 = [39.5, 40.5]): only 40 / 60, the
# same table as above, through every split two-by-two allows.
def test_n_total_and_prevalence_infeasible():
    r = table(LOOSE, MIDDLE, RISES, n_total=100, prevalence=Reported("40%"))
    assert r.tier is Tier.INFEASIBLE
    assert r.conflicts == (
        "n_pos = 40, n_neg = 60: rows 2 (≥ 6) and 3 (≥ 7): TP 34 at row 2 but 35 at row 3; TP cannot rise",
    )


def test_n_total_and_prevalence_feasible():
    r = table(LOOSE, MIDDLE, FALLS, n_total=100, prevalence=Reported("40%"))
    assert r.tier is Tier.FEASIBLE
    assert r.split == "n_pos = 40, n_neg = 60"
    assert r.witnesses == ("≥ 5: TP=36 TN=30", "≥ 6: TP=34 TN=40", "≥ 7: TP=33 TN=48")


# --- A row that fits no table -----------------------------------------------------------
# "86.0%" with n_pos = 40: [.8595, .8605] × 40 = [34.38, 34.42]; truncated [.86, .861) × 40 =
# [34.4, 34.44): no TP. The row is named, and the monotone test runs on the other rows.
def test_row_without_table_is_infeasible_and_named():
    r = table(LOOSE, row("≥ 6", "86.0%", "66.7%"), FALLS)
    assert r.tier is Tier.INFEASIBLE
    assert r.rows_without_table == ("row 2 (≥ 6)",)
    assert "Row 2 (≥ 6) fits no 2x2 table" in r.explanation
    assert r.witnesses == ("≥ 5: TP=36 TN=30", "≥ 7: TP=33 TN=48")  # the other rows still order
    assert r.notes == ()  # the note needs every row to fit on its own


# A row may give PPV and NPV too. Declared to be from this sample they narrow its tables, as in two-by-two
# (undeclared ones are not used: tests/test_ppv_npv_source.py), but the ordering uses TP and TN. Row 2 with PPV: TP 34, FP = 60 - 40 = 20: 34/54 = 63.0%.
def test_ppv_narrows_a_row():
    assert table(LOOSE, row("≥ 6", "85.0%", "66.7%", ppv="63.0%"), FALLS, n_pos=40, n_neg=60, ppv_npv_from_sample=True).tier is Tier.FEASIBLE
    r = table(LOOSE, row("≥ 6", "85.0%", "66.7%", ppv="70.0%"), FALLS, n_pos=40, n_neg=60, ppv_npv_from_sample=True)
    assert r.tier is Tier.INFEASIBLE
    assert r.rows_without_table == ("row 2 (≥ 6)",)


# Fits only if some value was truncated: tier 2. n_pos = 7: 5/7 = .714285... rounds to
# "71.43%" but truncates to "71.42%". "71.42%" is [.71415, .71425] × 7 = [4.99905, 4.99975]:
# no TP; truncated, [.71415, .7143) × 7 = [4.99905, 5.0001): TP 5.
def test_fit_only_when_truncated_is_tier_2():
    r = table(row("> 1", "85.7%", "50%"), row("> 2", "71.42%", "60%"), n_pos=7, n_neg=10)
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.witnesses == ("> 1: TP=6 TN=5", "> 2: TP=5 TN=6")


# --- Printed cells ---------------------------------------------------------------------
# A row may give the TP, FP, FN or TN the paper prints at that cutoff (any subset), as in
# two-by-two: only tables with exactly those cells are that row's tables.

# Cells that agree with the printed metrics change nothing: TP 36 and TN 30 are the only
# counts "90.0%" and "50.0%" allow (above).
def test_cells_that_agree_change_nothing():
    r = table(row("≥ 5", "90.0%", "50.0%", tp=36, tn=30), MIDDLE, FALLS)
    assert r.tier is Tier.FEASIBLE
    assert r.witnesses == ("≥ 5: TP=36 TN=30", "≥ 6: TP=34 TN=40", "≥ 7: TP=33 TN=48")


# Rows of cells only, no metric: TP 36, 34, 35 rises from row 2 to 3, as in the first test.
def test_rows_of_cells_only():
    r = table(row("≥ 5", tp=36, tn=30), row("≥ 6", tp=34, tn=40), row("≥ 7", tp=35, tn=48))
    assert r.tier is Tier.INFEASIBLE
    assert r.conflicts == ("rows 2 (≥ 6) and 3 (≥ 7): TP 34 at row 2 but 35 at row 3; TP cannot rise",)


# Cells pin a row inside what its metrics allow. n_pos = n_neg = 200: "90%" is
# [.895, .905] × 200 = [179, 181]: TP 179, 180 or 181; "50%" is [99, 101]: TN 99 to 101.
# Two equal rows fit (TP 179 twice, say); printed TP 179 then 181 rises.
def test_cells_pin_a_row_within_its_metrics():
    sizes = {"n_pos": 200, "n_neg": 200}
    assert table(row("> 1", "90%", "50%"), row("> 2", "90%", "50%"), **sizes).tier is Tier.FEASIBLE
    r = table(row("> 1", "90%", "50%", tp=179), row("> 2", "90%", "50%", tp=181), **sizes)
    assert r.tier is Tier.INFEASIBLE
    assert r.conflicts == ("rows 1 (> 1) and 2 (> 2): TP 179 at row 1 but 181 at row 2; TP cannot rise",)
    assert r.witnesses == ()


# A cell that disagrees with its row's metric: "85.0%" allows TP 34 only, the row prints
# TP 35 (35/40 = 87.5%). The row fits no table and is named.
def test_cell_against_its_metric_is_a_row_without_table():
    r = table(LOOSE, row("≥ 6", "85.0%", "66.7%", tp=35), FALLS)
    assert r.tier is Tier.INFEASIBLE
    assert r.rows_without_table == ("row 2 (≥ 6)",)
    assert r.witnesses == ("≥ 5: TP=36 TN=30", "≥ 7: TP=33 TN=48")


# Cells that disagree with the group sizes: TP + FN = 30 + 12 = 42, but n_pos = 40; and a
# TN of 61 with n_neg = 60. Each row is named with its arithmetic.
def test_cells_against_the_group_sizes_give_the_arithmetic():
    r = table(LOOSE, row("≥ 6", tp=30, fn=12), row("≥ 7", tn=61))
    assert r.tier is Tier.INFEASIBLE
    assert r.rows_without_table == ("row 2 (≥ 6)", "row 3 (≥ 7)")
    assert "TP + FN = 30 + 12 = 42, but n_pos = 40" in r.explanation
    assert "TN = 61 is more than n_neg = 60" in r.explanation


# With n_total and the prevalence, the cells hold in every split tried: the rows of
# cells only above, n_total = 100 and "40%" (only 40 / 60).
def test_cells_with_n_total_and_prevalence():
    r = table(
        row("≥ 5", tp=36, tn=30), row("≥ 6", tp=34, tn=40), row("≥ 7", tp=33, tn=48),
        n_total=100, prevalence=Reported("40%"),
    )
    assert r.tier is Tier.FEASIBLE
    assert r.split == "n_pos = 40, n_neg = 60"


@pytest.mark.parametrize(
    "rows, sizes, message",
    [
        ([LOOSE], {"n_pos": 40, "n_neg": 60}, "at least two rows"),
        ([LOOSE, CutoffRow("≥ 6", {})], {"n_pos": 40, "n_neg": 60}, "row 2 .* no metric or printed cell"),
        ([LOOSE, CutoffRow("≥ 6", {}, {"tp": -1})], {"n_pos": 40, "n_neg": 60}, "row 2 .*tp"),
        ([LOOSE, CutoffRow("≥ 6", {}, {"tq": 3})], {"n_pos": 40, "n_neg": 60}, "row 2 .* tq"),
        (
            [LOOSE, CutoffRow("≥ 6", {"prevalence": Reported("40%")})],
            {"n_pos": 40, "n_neg": 60},
            "row 2 .* prevalence",
        ),
        ([LOOSE, MIDDLE], {}, "give n_pos and n_neg, or n_total"),
    ],
)
def test_input_errors(rows, sizes, message):
    with pytest.raises(InputError, match=message):
        check_cutoff_table(rows=rows, **sizes)


def test_is_experimental():
    assert table(LOOSE, MIDDLE).experimental
