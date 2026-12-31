"""When a t or F beside group summaries is tested (issue #79, ADR 0022): only
if its printed degrees of freedom are those of a test computed here. All
numbers are invented.

The two groups of test_independent_t.py, 10.00 ± 2.00 (n 10) and 12.00 ± 6.00
(n 40): Student t = 1.03, df 48, p = .307; Welch t = 1.75, df 43.84, p = .086.

Three groups, 10.00 ± 1.00 (n 10), 11.00 ± 3.00 (n 20), 12.00 ± 6.00 (n 30):
    classic: F(2, 57) = 0.776, p = .465;  Welch: F(2, 36.76) = 2.159, p = .130
    (test_one_way_anova.py)
    Brown-Forsythe: F* = SSB / D, SSB = 33.3333,
        D = sum (1 - n/N) sd² = 5/6 × 1 + 2/3 × 9 + 1/2 × 36 = 24.8333, F* = 1.3423,
        df2 = D² / sum (((1 - n/N) sd²)² / (n - 1))
            = 616.694 / (0.6944/9 + 36/19 + 324/29) = 616.694 / 13.1443 = 46.917,
        p = .271

The book's paired example (test_paired_t.py): 14.5 ± 3.03 and 13.3 ± 5.46,
n = 10, t(9) = 0.92, p = .382.
"""

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.independent_t import check_independent_t
from dtacheck.checks.one_way_anova import check_one_way_anova
from dtacheck.checks.paired_t import check_paired_t
from dtacheck.errors import InputError
from dtacheck.reported import Group, Reported, ReportedP


def R(x):
    return None if x is None else Reported(x)


def P(x):
    return None if x is None else ReportedP(x)


def two(t=None, p=None, df=None, **kw):
    return check_independent_t(mean1=R("10.00"), sd1=R("2.00"), n1=10, mean2=R("12.00"), sd2=R("6.00"), n2=40,
                               t=R(t), p=P(p), df=R(df), **kw)


def three(f=None, p=None, df1=None, df2=None, **kw):
    groups = [Group(R(m), R(s), n) for m, s, n in (("10.00", "1.00", 10), ("11.00", "3.00", 20), ("12.00", "6.00", 30))]
    return check_one_way_anova(groups=groups, f=R(f), p=P(p), df1=R(df1), df2=R(df2), **kw)


def paired(t=None, p=None, df=None, **kw):
    return check_paired_t(mean1=R("14.5"), sd1=R("3.03"), mean2=R("13.3"), sd2=R("5.46"), n=10, t=R(t), p=P(p), df=R(df), **kw)


def tier(r):
    return r.tier.value


def codes(r):
    return [n.code for n in r.notes]


# --- The printed df says whether the statistic is tested ---------------------------------------

@pytest.mark.parametrize("df, test, tested", [
    ("48", None, True),       # n1 + n2 - 2
    ("48.0", None, True),
    ("43.8", None, True),     # Welch's, with decimals
    ("44", None, False),      # may be an ANCOVA's, with patients missing
    ("44", "welch", True),    # Welch's, rounded, by name
    ("43", "welch", True),    # ... truncated
    ("44", "student", False),
    ("47", None, False),      # n1 + n2 - 3: an ANCOVA with one covariate
    ("45.8", None, False),    # another model's (Satterthwaite)
    ("87", None, False),      # a post hoc test, the variance pooled over more groups
    (None, None, False),
    (None, "student", False),
    ("48", "other", False),
])
def test_independent_t_by_df(df, test, tested):
    right, wrong = two("1.75", df=df, test=test), two("2.60", df=df, test=test)
    assert tier(right) == ("feasible" if tested else "not_checkable")
    assert tier(wrong) == ("infeasible" if tested else "not_checkable")
    assert ("df" in right.inputs_tested) is tested
    if not tested and test != "other":
        assert ("df" in right.explanation) and ("ANCOVA" in right.explanation)


@pytest.mark.parametrize("df1, df2, test, tested", [
    ("2", "57", None, True),               # k - 1 and N - k
    ("2", "36.8", None, True),             # Welch's
    ("2", "46.9", None, True),             # Brown-Forsythe's
    ("2", "37", None, False),
    ("2", "37", "welch", True),
    ("2", "37", "brown-forsythe", False),
    ("2", "47", "brown-forsythe", True),
    ("2", "56", None, False),              # an ANCOVA's
    ("2", "54", None, False),              # a two-way model's
    ("1", "57", None, False),
    ("1.8", "57", None, False),            # Greenhouse-Geisser
    ("2", None, None, False),
    (None, "57", None, False),
    (None, None, "anova", False),
])
def test_one_way_anova_by_df(df1, df2, test, tested):
    assert tier(three("0.78", df1=df1, df2=df2, test=test)) == ("feasible" if tested else "not_checkable")
    assert tier(three("4.10", df1=df1, df2=df2, test=test)) == ("infeasible" if tested else "not_checkable")


@pytest.mark.parametrize("df, test, tested", [
    ("9", None, True), ("9.0", None, True), ("18", None, False), ("8", "paired-t", False), (None, "paired-t", False),
    ("9", "other", False)])
def test_paired_t_by_df(df, test, tested):
    assert tier(paired("0.92", df=df, test=test)) == ("feasible" if tested else "not_checkable")
    assert tier(paired("3.10", df=df, test=test)) == ("infeasible" if tested else "not_checkable")


def test_brown_forsythe_is_tried():
    r = three("1.34", "= .271", "2", "46.9", test="brown-forsythe", ordinary_p=True)
    assert r.matched == ("F: Brown-Forsythe (F*)", "p: Brown-Forsythe (F*)")
    # Of two groups it is Welch's t test: F* = 1.75412² = 3.077, df2 43.84.
    groups = [Group(R("10.00"), R("2.00"), 10), Group(R("12.00"), R("6.00"), 40)]
    r = check_one_way_anova(groups=groups, f=R("3.08"), df1=R("1"), df2=R("43.8"))
    assert r.matched == ("Welch (unequal variances)", "Brown-Forsythe (F*)")


# --- The p beside it ----------------------------------------------------------------------------

def test_a_student_t_beside_a_welch_p():
    r = two("1.03", ".086", "48", ordinary_p=True)
    assert tier(r) == "feasible"
    assert r.matched == ("t: Student", "p: Welch two-sided")
    assert tier(three("0.78", ".130", "2", "57", ordinary_p=True)) == "feasible"


@pytest.mark.parametrize("p, declared, note", [
    (".307", "feasible", "fits-ordinary-p"),
    (".086", "feasible", "fits-non-default-p"),          # Welch's, beside Student's t
    (".921", "infeasible", "fits-non-default-p"),        # .307 × 3
    (".500", "infeasible", "fits-no-computed-test"),
])
def test_p_is_a_flag_only_if_declared_ordinary(p, declared, note):
    assert tier(two("1.03", p, "48", ordinary_p=True)) == declared
    r = two("1.03", p, "48")
    assert tier(r) == "feasible" and codes(r) == [note]  # the t is tested, the p is not
    assert r.inputs_tested == ("mean1", "sd1", "n1", "mean2", "sd2", "n2", "t", "df")


def test_a_paired_p_is_a_flag_only_if_declared_ordinary():
    assert tier(paired("0.92", ".382", "9", ordinary_p=True)) == "feasible"
    assert tier(paired("0.92", ".050", "9", ordinary_p=True)) == "infeasible"
    r = paired("0.92", ".050", "9")
    assert (tier(r), codes(r)) == ("feasible", ["fits-no-computed-test"])
    assert codes(paired("0.92", ".382", "9")) == ["fits-ordinary-p"]


@pytest.mark.parametrize("call, right, wrong, name", [
    (two, ".307", ".500", "student"), (three, ".465", ".700", "anova"), (paired, ".382", ".050", "paired-t")])
def test_a_p_alone_needs_the_name_of_the_test(call, right, wrong, name):
    for given in ({}, {"test": name}, {"ordinary_p": True}):
        r = call(p=wrong, **given)
        assert tier(r) == "not_checkable" and codes(r) == ["fits-no-computed-test"]
        assert codes(call(p=right, **given)) == ["fits-ordinary-p"]
    assert tier(call(p=wrong, ordinary_p=True, test=name)) == "infeasible"
    assert tier(call(p=right, ordinary_p=True, test=name)) == "feasible"
    r = call(p=wrong, ordinary_p=True, test="other")
    assert (tier(r), r.notes) == ("not_checkable", ())


@pytest.mark.parametrize("call, value, right, wrong, name", [
    (two, "1.03", ".307", ".500", "student"), (three, "0.78", ".465", ".700", "anova"), (paired, "0.92", ".382", ".050", "paired-t")])
def test_a_p_beside_a_t_or_f_without_df_is_never_tested(call, value, right, wrong, name):
    # A paper that names the t test may print the t and p of an adjusted or a post hoc test.
    for test in (None, name):
        r = call(value, wrong, test=test, ordinary_p=True)
        assert (tier(r), r.inputs_tested, codes(r)) == ("not_checkable", (), ["fits-no-computed-test"])
        assert "the p" in r.explanation.lower() and "degrees of freedom" in r.explanation
        assert codes(call(value, right, test=test, ordinary_p=True)) == ["fits-ordinary-p"]


def test_nor_with_half_of_an_fs_df():
    assert tier(three("0.78", ".700", "2", test="anova", ordinary_p=True)) == "not_checkable"


def test_another_models_df_leaves_the_p_alone_too():
    for r in (two("1.03", ".500", "47", test="student", ordinary_p=True),
              three("0.78", ".700", "2", "56", test="anova", ordinary_p=True),
              paired("0.92", ".900", "18", test="paired-t", ordinary_p=True)):
        assert (tier(r), r.notes) == ("not_checkable", ())


@pytest.mark.parametrize("call, kw, message", [
    (two, dict(t="1.03", df="-48"), "above 0"), (two, dict(t="1.03", df="48%"), "percent"),
    (three, dict(f="0.78", df1="0", df2="57"), "above 0"), (paired, dict(t="0.92", df="0"), "above 0"),
    (two, dict(t="1.03", test="t"), "test must be one of"), (three, dict(f="0.78", test="student"), "test must be one of"),
    (paired, dict(t="0.92", test="student"), "test must be one of"),
])
def test_input_errors(call, kw, message):
    with pytest.raises(InputError, match=message):
        call(**kw)


# --- Honest results of other models are not flagged (the table of issue #79) --------------------

def _ols(y, *columns):
    """The residual sum of squares and df of a least-squares fit."""
    x = np.column_stack([np.ones(len(y)), *columns])
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    return float(((y - x @ beta) ** 2).sum()), len(y) - int(rank)


def _f(y, reduced, full):
    (rss0, df0), (rss1, df1) = _ols(y, *reduced), _ols(y, *full)
    return (rss0 - rss1) / (df0 - df1) / (rss1 / df1), df0 - df1, df1


def _groups(rng, k, equal=False):
    sizes = [int(n) for n in (np.full(k, rng.integers(10, 80)) if equal else rng.integers(10, 80, size=k))]
    return [rng.normal(50 + rng.normal(0, 5), rng.uniform(5, 20), size=n) for n in sizes]


def _dummies(samples):
    which = np.repeat(np.arange(len(samples)), [len(s) for s in samples])
    return [(which == k).astype(float) for k in range(1, len(samples))]


def _stats(samples):
    return [Group(R(f"{s.mean():.1f}"), R(f"{s.std(ddof=1):.1f}"), len(s)) for s in samples]


def _check(samples, statistic, p, df1, df2, digits=0, **kw):
    groups = _stats(samples)
    if len(samples) == 2 and df1 is None:
        a, b = groups
        return check_independent_t(mean1=a.mean, sd1=a.sd, n1=a.n, mean2=b.mean, sd2=b.sd, n2=b.n,
                                   t=R(f"{statistic:.2f}"), df=R(f"{df2:.{digits}f}"), p=P(f"= {p:.3f}"), **kw)
    return check_one_way_anova(groups=groups, f=R(f"{statistic:.2f}"), df1=R(str(df1)), df2=R(f"{df2:.{digits}f}"),
                               p=P(f"= {p:.3f}"), **kw)


def _covariate(rng, samples):
    y = np.concatenate(samples)
    x = 0.8 * (y - y.mean()) + rng.normal(0, 8, size=len(y))
    return y + 0.7 * x, x


def ancova_t(rng):
    samples = _groups(rng, 2)
    y, x = _covariate(rng, samples)
    f, _, df = _f(y, [x], [x, *_dummies(samples)])
    return _check(np.split(y, [len(samples[0])]), f**0.5, stats.f.sf(f, 1, df), None, df, ordinary_p=True)


def post_hoc_t(rng):
    samples = _groups(rng, 3)
    rss, df = _ols(np.concatenate(samples), *_dummies(samples))
    a, b = samples[:2]
    t = (a.mean() - b.mean()) / (rss / df * (1 / len(a) + 1 / len(b))) ** 0.5
    return _check([a, b], t, 2 * stats.t.sf(abs(t), df), None, df, ordinary_p=True)


def paired_as_independent(rng):
    a, b = _groups(rng, 2, equal=True)
    b = b + 0.8 * (a - a.mean())
    test = stats.ttest_rel(a, b)
    return _check([a, b], test.statistic, test.pvalue, None, len(a) - 1, ordinary_p=True)


def student_t_welch_p(rng):
    a, b = _groups(rng, 2)
    t, p = stats.ttest_ind(a, b).statistic, stats.ttest_ind(a, b, equal_var=False).pvalue
    return _check([a, b], t, p, None, len(a) + len(b) - 2, ordinary_p=True)


def welch_t(rng):
    a, b = _groups(rng, 2)
    test = stats.ttest_ind(a, b, equal_var=False)
    digits = int(rng.integers(0, 3))
    return _check([a, b], test.statistic, test.pvalue, None, test.df, digits, ordinary_p=True, test=None if digits else "welch")


def ancova_f(rng):
    samples = _groups(rng, 3)
    y, x = _covariate(rng, samples)
    f, df1, df2 = _f(y, [x], [x, *_dummies(samples)])
    return _check(np.split(y, np.cumsum([len(s) for s in samples])[:-1]), f, stats.f.sf(f, df1, df2), df1, df2, ordinary_p=True)


def two_way_f(rng):
    samples = _groups(rng, 3)
    y, d = np.concatenate(samples), _dummies(samples)
    second = rng.integers(0, 2, size=len(y)).astype(float)
    y = y + 15 * second
    f, df1, df2 = _f(y, [second], [second, *d])
    return _check(np.split(y, np.cumsum([len(s) for s in samples])[:-1]), f, stats.f.sf(f, df1, df2), df1, df2, ordinary_p=True)


def brown_forsythe(rng):
    samples = _groups(rng, int(rng.integers(2, 5)))
    total = sum(map(len, samples))
    grand = np.concatenate(samples).mean()
    v = [(1 - len(s) / total) * s.var(ddof=1) for s in samples]
    f = sum(len(s) * (s.mean() - grand) ** 2 for s in samples) / sum(v)
    df2 = sum(v) ** 2 / sum(x * x / (len(s) - 1) for x, s in zip(v, samples))
    df1, digits = len(samples) - 1, int(rng.integers(0, 3))
    return _check(samples, f, stats.f.sf(f, df1, df2), df1, df2, digits, ordinary_p=True, test=None if digits else "brown-forsythe")


@pytest.mark.parametrize("honest, tested", [
    (ancova_t, False), (post_hoc_t, False), (paired_as_independent, False), (student_t_welch_p, True), (welch_t, True),
    (ancova_f, False), (two_way_f, False), (brown_forsythe, True)])
def test_honest_results_of_other_models_are_never_flagged(honest, tested):
    rng = np.random.default_rng(79)
    assert {tier(honest(rng)) for _ in range(300)} == {"feasible" if tested else "not_checkable"}
