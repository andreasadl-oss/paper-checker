"""A p printed beside its statistic (issue #78, ADR 0021): it can be a flag
only if it is declared the *ordinary p* of that statistic. Undeclared it is
compared with every method computed, and a note says what it fits.

Tails by hand or SciPy (`stats.t.sf`, `chi2.sf`, `f.sf`), as R's.
"""

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.chi_squared import check_chi_squared
from dtacheck.checks.f_to_p import check_f_to_p
from dtacheck.checks.statistic_to_p import check_statistic_to_p
from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier
from rounding import round_float

ORDINARY, OTHER, NONE = "fits-ordinary-p", "fits-non-default-p", "fits-no-computed-test"


def notes(r):
    return [n.code for n in r.notes]


def statistic(name, value, p, ordinary_p=False, sidedness=None, **df):
    check = {"f": check_f_to_p, "z": check_z_or_q, "q": check_z_or_q}.get(name, check_statistic_to_p)
    more = {} if name == "f" else {"sidedness": sidedness}
    return check(**{name: Reported(value)}, p=ReportedP(p), ordinary_p=ordinary_p, **df, **more)


# Every row: the ordinary p, and two others.
#   t(28) = 2.20: two-sided .0358 to .0366; times 3, .1075 to .1099.
#   χ²(1) = 5.00: .0253 (12 of 40 against 4 of 40); times 3, .0760; Fisher's
#     .048 is no multiple (times 2: .0506 to .0509).
#   r(48) = .31: .0259 to .0313; times 4, .103 to .125.
#   Z = 2.10: .0353 to .0362; times 2, .0706 to .0723.
#   Q(2) = 6.00: exp(-3) = .0498; times 2, .0996.
#   F(2, 40) = 4.00: (1 + 8/40)^-20 = .0261. Epsilon 1/2 gives F(1, 20), .0593, so
#     .045 is a Greenhouse-Geisser p of an epsilon between; .09 is above every
#     one of them, and no multiple (3: .078, 4: .104).
CASES = [
    ("t", "2.20", {"df": 28}, "= .036", "= .108", "Bonferroni × 3", "= .004"),
    ("chi2", "5.00", {"df": 1}, "= .025", "= .076", "Bonferroni × 3", "= .048"),
    ("r", ".31", {"df": 48}, "= .03", "= .11", "Bonferroni × 4", "= .001"),
    ("z", "2.10", {}, "= .036", "= .071", "Bonferroni × 2", "= .003"),
    ("q", "6.00", {"df": 2}, "= .050", "= .100", "Bonferroni × 2", "= .080"),
    ("f", "4.00", {"df1": 2, "df2": 40}, "= .026", "= .045", "Greenhouse-Geisser", "= .090"),
]


@pytest.mark.parametrize("name, value, df, ordinary, other, method, none", CASES)
def test_undeclared_a_note_says_what_the_p_fits(name, value, df, ordinary, other, method, none):
    for p, code in ((ordinary, ORDINARY), (other, OTHER), (none, NONE)):
        r = statistic(name, value, p, **df)
        assert r.tier is Tier.NOT_CHECKABLE and r.inputs_tested == ()
        assert notes(r) == [code]
        assert (r.matched == ()) == (code == NONE)
        assert "not entered as the ordinary p" in r.explanation
    fits_other = statistic(name, value, other, **df)
    assert method in fits_other.notes[0].text and any(method in m for m in fits_other.matched)
    assert "entered" in fits_other.notes[0].text  # not: "the paper does not mention it"


@pytest.mark.parametrize("name, value, df, ordinary, other, method, none", CASES)
def test_declared_only_the_ordinary_p_passes(name, value, df, ordinary, other, method, none):
    fits = statistic(name, value, ordinary, ordinary_p=True, **df)
    assert fits.tier is Tier.FEASIBLE and fits.notes == ()
    assert fits.inputs_tested == (name, *df, "p")
    for p in (other, none):
        r = statistic(name, value, p, ordinary_p=True, **df)
        assert r.tier is Tier.INFEASIBLE and not {ORDINARY, OTHER, NONE} & set(notes(r))
        assert "rests on" in r.explanation
        assert (method in r.explanation) == (p == other)


# F with 1 numerator df has no Greenhouse-Geisser correction (epsilon is 1).
# F(1, 40) = 4.00: .0523. ".060" is no multiple of it (.105).
def test_no_epsilon_with_one_df():
    assert notes(statistic("f", "4.00", "= .060", df1=1, df2=40)) == [NONE]


# A p that fits only one-sided, or only truncated, fits the ordinary p: the
# notes on a tested p (sidedness, STALT, decision error) need a declared one.
def test_what_counts_as_the_ordinary_p():
    one_sided = statistic("t", "2.20", "= .018", df=28)
    assert notes(one_sided) == [ORDINARY] and "one-sided" in one_sided.notes[0].text
    assert notes(statistic("t", "2.20", "= .018", df=28, ordinary_p=True)) == ["one-sided-not-stated"]
    assert notes(statistic("t", "2.20", "= .03", df=28)) == [ORDINARY]  # truncated
    assert notes(statistic("z", "8.50", "< .001")) == [ORDINARY]


# A one-sided p times 2k is the two-sided one times k: only that is named.
# With one-sided stated, .018 times 3 is .054.
def test_bonferroni_is_read_on_the_stated_side():
    assert statistic("t", "2.20", "= .108", df=28).matched == ("t two-sided, Bonferroni × 3",)
    r = statistic("t", "-2.20", "= .054", df=28, sidedness="less")
    assert r.matched == ("t one-sided (less), Bonferroni × 3",)
    # A claim that several multiples meet: .036 is below .05, 2 to 20 times it not.
    assert statistic("t", "2.20", "n.s.", df=28).matched == ("t two-sided, Bonferroni × 2 to × 20",)


def test_nothing_to_test_carries_no_note():
    assert check_statistic_to_p(t=Reported("2.20"), df=28).notes == ()
    assert statistic("t", "2.20", ">= 0", df=28).notes == ()


# --- chi-squared -----------------------------------------------------------------------
# 12 of 40 against 4 of 40: Pearson 5.00 (.0253), Yates 3.83 (.0503), Fisher .0482.
FORTY = [[12, 28], [4, 36]]


def table(chi2, p, table=FORTY, **kw):
    return check_chi_squared(table=table, chi2=Reported(chi2), p=ReportedP(p), **kw)


@pytest.mark.parametrize("p, code, method", [
    (".025", ORDINARY, "Pearson"), (".048", OTHER, "Fisher"), (".076", OTHER, "Pearson, Bonferroni × 3"),
    (".0127", ORDINARY, "one-sided"), (".031", NONE, ""),
])
def test_a_p_beside_a_chi_squared_gets_the_same_notes(p, code, method):
    r = table("5.00", p)
    assert r.tier is Tier.FEASIBLE and r.inputs_tested == ("table", "chi2")  # the χ² is tested
    assert notes(r) == [code]
    assert method in r.notes[0].text
    assert "p beside it was not tested" in r.explanation


def test_beside_a_chi_squared_the_name_makes_the_p_testable():
    assert table("5.00", ".048", test="chi-squared").inputs_tested == ("table", "chi2", "p", "test")
    for p in (".076", ".031"):
        r = table("5.00", p, test="chi-squared")
        assert r.tier is Tier.INFEASIBLE and r.notes == ()
        assert "rests on" in r.explanation


# The ordinary p is the printed χ²'s own: beside Yates's χ², Yates's p, and
# Pearson's is another test's. Beside a χ² that nothing gives, Pearson's.
def test_the_ordinary_p_is_that_of_the_printed_chi_squared():
    assert notes(table("3.83", ".050")) == [ORDINARY]
    assert notes(table("3.83", ".025", sidedness="two-sided")) == [OTHER]
    assert notes(table("3.83", ".025")) == [ORDINARY]  # half of Yates's .0503: one-sided
    wrong = table("4.50", ".025")
    assert wrong.tier is Tier.INFEASIBLE and notes(wrong) == [ORDINARY]


# [10, 20, 30] / [20, 20, 10]: Pearson 12.53, 2 df. A trend χ² is at most that, so
# "5.00" may be one, whatever the undeclared p (.082 is its tail with 2 df).
# With .025, its tail with 1 df, the trend explains both, so the p has no note.
def test_an_undeclared_p_does_not_lift_the_trend_exception():
    for p, more in ((".082", [NONE]), (".025", [])):
        r = table("5.00", p, [[10, 20, 30], [20, 20, 10]])
        assert r.tier is Tier.NOT_CHECKABLE and r.inputs_tested == ()
        assert notes(r) == [*more, "may-be-trend"]


# --- Property: an honest p of any method, undeclared, is never a flag, and is
# noted as what it is -------------------------------------------------------------------

def _epsilon(data):
    """Greenhouse and Geisser's estimate, from the conditions' covariances."""
    k = data.shape[1]
    centre = np.eye(k) - 1 / k
    s = centre @ np.cov(data.T) @ centre
    return float(np.trace(s) ** 2 / ((k - 1) * (s**2).sum()))


def _honest(rng):
    """(statistic, value, df, ordinary p, {method: p}) from invented data."""
    kind = str(rng.choice(["t", "chi2", "z", "q", "f"]))
    n = int(rng.integers(8, 60))
    if kind == "t":
        x, y = rng.normal(rng.choice([0, .5]), 1, n), rng.normal(0, 1, n)
        t, p = stats.ttest_ind(x, y)
        return kind, float(t), {"df": 2 * n - 2}, p, {}
    if kind == "chi2":
        counts = rng.integers(3, 40, size=(2, 2))
        x2, p, _, _ = stats.chi2_contingency(counts, correction=False)
        return kind, x2, {"df": 1}, p, {"exact": stats.fisher_exact(counts)[1], "yates": stats.chi2_contingency(counts)[1]}
    if kind == "z":
        n = min(n, 15)
        x, y = rng.normal(rng.choice([0, 1]), 1, n), rng.normal(0, 1, n)
        u = stats.mannwhitneyu(x, y, method="exact")
        z = (u.statistic - n * n / 2) / np.sqrt(n * n * (2 * n + 1) / 12)
        return kind, float(z), {}, 2 * stats.norm.sf(abs(z)), {"exact": u.pvalue}
    if kind == "q":  # three related proportions; its exact p, by McNemar's idea, from 2,000 permutations
        x = (rng.random((n, 3)) < rng.uniform(.2, .8, size=3)).astype(int)
        def q(x):
            c, r = x.sum(axis=-2), x.sum(axis=-1)
            below = (3 * r - r**2).sum(axis=-1)
            return 2 * (3 * (c**2).sum(axis=-1) - c.sum(axis=-1) ** 2) / np.maximum(below, 1)
        shuffled = rng.permuted(np.broadcast_to(x, (2000, n, 3)), axis=2)
        return kind, float(q(x)), {"df": 2}, stats.chi2.sf(q(x), 2), {"exact": float((q(shuffled) >= q(x) - 1e-9).mean())}
    k = int(rng.integers(3, 6))
    data = rng.normal(0, 1, (n, 1)) + rng.normal(0, 1, (n, k)) * np.linspace(1, 3, k) + rng.choice([0, .5]) * np.arange(k)
    rows, cols, all_ = data.mean(axis=1, keepdims=True), data.mean(axis=0), data.mean()
    d1, d2 = k - 1, (k - 1) * (n - 1)
    f = n * ((cols - all_) ** 2).sum() / d1 / (((data - rows - cols + all_) ** 2).sum() / d2)
    e = _epsilon(data)
    return kind, float(f), {"df1": d1, "df2": d2}, stats.f.sf(f, d1, d2), {"greenhouse-geisser": stats.f.sf(f, e * d1, e * d2)}


def test_property_an_honest_p_of_any_method_is_never_flagged_undeclared():
    rng = np.random.default_rng(78)
    seen = {}
    for _ in range(1500):
        name, value, df, ordinary, others = _honest(rng)
        k = int(rng.integers(2, 21))
        methods = {"ordinary": ordinary, "bonferroni": min(1.0, k * ordinary), **others}
        method = str(rng.choice(list(methods)))
        text = "= " + round_float(float(methods[method]), 3)
        printed = round_float(value, 2)
        r = statistic(name, printed, text, **df)
        case = (name, printed, df, method, text, r.explanation)
        assert r.tier is Tier.NOT_CHECKABLE and r.inputs_tested == (), case
        (code,) = notes(r)
        # A p we compute is recognised; an exact one cannot be.
        assert code == ORDINARY if method == "ordinary" else code in (ORDINARY, OTHER) or method in ("exact", "yates"), case
        if method == "ordinary":
            assert statistic(name, printed, text, ordinary_p=True, **df).tier is Tier.FEASIBLE, case
        seen.setdefault((name, method), []).append(code)
    assert len(seen) == 15 and min(map(len, seen.values())) >= 30, {k: len(v) for k, v in seen.items()}
    # Most exact p are given by none: this is why "none fits" is no flag.
    assert NONE in seen["z", "exact"] and NONE in seen["chi2", "exact"]


def test_property_an_altered_p_is_caught_when_declared():
    rng = np.random.default_rng(79)
    flagged, tried = 0, 0
    while tried < 200:
        name, value, df, p, _ = _honest(rng)
        if not .002 < p < .6:
            continue
        tried += 1
        text = "= " + round_float(float(p * rng.choice([.5, .7, 1.3, 1.5])), 3)
        flagged += statistic(name, round_float(value, 2), text, ordinary_p=True, **df).tier is Tier.INFEASIBLE
        assert statistic(name, round_float(value, 2), text, **df).tier is Tier.NOT_CHECKABLE
    assert flagged >= 170
