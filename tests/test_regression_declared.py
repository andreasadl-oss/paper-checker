"""`regression`: what each declaration allows (issue #80, ADR 0023).

`statistic_name` (t, z or wald) lets a statistic that is not B / SE be a flag,
`ordinary_p` a p that is not the statistic's own. Without them the values are
compared, and a note says what they fit.

The row, worked by hand (tails from SciPy): B = 0.52 and SE = 0.21, so
B / SE is in [.515 / .215, .525 / .205] = [2.395, 2.561], squared
[5.737, 6.559]. Read as an odds ratio, |ln .52| / .21 is in [2.997, 3.237],
squared [8.98, 10.48], and .52 |ln .52| / .21 in [1.573, 1.667], squared
[2.47, 2.78].

- t = 2.48 fits. With 96 df its p is .0147 to .0151, printed .015; times 3
  (Bonferroni) .0441 to .0452, printed .045.
- A likelihood-ratio χ² of 5.40 is in none of these ranges, read as t or
  as t². Its own p, 2 tail_z(sqrt 5.40 = 2.324) = .0201, is printed .020.
- No method gives p = .005 beside t = 2.48: one-sided it is .0065 (z) or .0074
  (t), and a correction only makes it larger. The coefficient and SE alone
  give no p below .0006 (z one-sided at 3.237, as an odds ratio).
"""

import math

import numpy as np
import pytest
from scipy import stats

from dtacheck.checks.regression import check_regression
from dtacheck.errors import InputError
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier

STATISTIC, ORDINARY, OTHER, NONE = "fits-b-over-se", "fits-ordinary-p", "fits-non-default-p", "fits-no-computed-test"


def row(statistic="2.48", p="= .015", name=None, ordinary=False, df=96, b="0.52", se="0.21", **kw):
    return check_regression(
        coefficient=b and Reported(b), se=se and Reported(se), statistic=statistic and Reported(statistic),
        p=p and ReportedP(p), df=df, statistic_name=name, ordinary_p=ordinary, **kw)


def outcome(r):
    return r.tier.value, [n.code for n in r.notes]


LR = dict(statistic="5.40", p="= .020", df=None)


# --- Nothing declared: never a flag ------------------------------------------------------------

@pytest.mark.parametrize("values, notes", [
    ({}, [STATISTIC, ORDINARY]),
    (LR, [NONE, ORDINARY]),  # its p follows from the χ² itself
    (dict(p="= .045"), [STATISTIC, OTHER]),
    (dict(p="= .0001"), [STATISTIC, NONE]),
    (dict(statistic="3.48", p=None), [NONE]),
    (dict(statistic=None), [ORDINARY]),
    (dict(statistic=None, p="= .0001"), [NONE]),
    (dict(b=None, se=None), [ORDINARY]),
    (dict(b=None, se=None, p="= .045"), [OTHER]),
])
def test_undeclared_values_get_a_note_each(values, notes):
    r = row(**values)
    assert outcome(r) == ("not_checkable", notes)
    assert r.inputs_tested == ()
    assert r.methods_tried and r.reported


# --- The statistic's name ------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["t", "z", "wald"])
def test_a_named_statistic_that_is_not_b_over_se_is_a_flag(name):
    r = row(statistic="3.48", p=None, name=name)
    assert outcome(r) == ("infeasible", [])
    assert r.inputs_tested == ("coefficient", "se", "statistic")
    assert "statistic being named" in r.explanation


@pytest.mark.parametrize("p, notes", [("= .015", [ORDINARY]), ("= .045", [OTHER]), ("= .005", [NONE])])
def test_a_named_statistic_is_tested_beside_an_undeclared_p(p, notes):
    r = row(p=p, name="t")
    assert outcome(r) == ("feasible", notes)
    assert r.inputs_tested == ("coefficient", "se", "statistic")


def test_an_undeclared_p_beside_a_wrong_statistic_may_fit_either():
    # t = 3.48 with 96 df gives p = .0008; B / SE gives .012 to .0185.
    for p in ("= .0008", "= .015"):
        assert outcome(row(statistic="3.48", p=p, name="t")) == ("infeasible", [ORDINARY])


# --- The ordinary p ------------------------------------------------------------------------------

def test_an_ordinary_p_is_tested_beside_an_unnamed_statistic():
    assert outcome(row(**LR, ordinary=True)) == ("feasible", [NONE])
    assert outcome(row(ordinary=True)) == ("feasible", [STATISTIC])
    r = row(p="= .0001", ordinary=True)
    assert outcome(r) == ("infeasible", [STATISTIC])
    assert r.inputs_tested == ("coefficient", "se", "statistic", "p", "df")


def test_a_declared_p_that_fits_as_a_corrected_one_says_so():
    for name in (None, "t"):
        r = row(p="= .045", name=name, ordinary=True)
        assert r.tier is Tier.INFEASIBLE
        assert "Bonferroni × 3" in r.explanation and "being declared the ordinary one" in r.explanation


def test_both_declared_must_fit_together():
    assert outcome(row(name="t", ordinary=True)) == ("feasible", [])
    assert outcome(row(**LR, name="wald", ordinary=True)) == ("infeasible", [])


def test_notes_on_a_tested_p_need_the_declaration():
    # t = 12 with 200 df: p is about 1e-25.
    values = dict(b="1.20", se="0.10", statistic="12.0", p="< .001", df=200, name="t")
    assert outcome(row(**values)) == ("feasible", [ORDINARY])
    assert outcome(row(**values, ordinary=True)) == ("feasible", ["p-far-below-threshold"])


def test_an_unknown_name_is_an_input_error():
    with pytest.raises(InputError, match="statistic_name must be one of t, z, wald"):
        row(name="F")


# --- Property: the honest rows of issue #80, undeclared, are never flagged ------------------------

def _firth(x, y):
    """Firth's logistic regression of y on x: B, its SE and the penalised
    likelihood-ratio χ² of B."""
    def fit(design):
        beta = np.zeros(design.shape[1])
        for _ in range(200):
            mu = 1 / (1 + np.exp(-design @ beta))
            w = mu * (1 - mu)
            cov = np.linalg.inv(design.T @ (design * w[:, None]))
            h = w * np.einsum("ij,jk,ik->i", design, cov, design)
            step = cov @ design.T @ (y - mu + h * (0.5 - mu))
            beta = beta + np.clip(step, -1, 1)
            if abs(step).max() < 1e-9:
                break
        return beta, cov
    def penalised(eta, design):
        mu = 1 / (1 + np.exp(-eta))
        info = design.T @ (design * (mu * (1 - mu))[:, None])
        return float(np.sum(y * np.log(mu) + (1 - y) * np.log(1 - mu)) + 0.5 * np.linalg.slogdet(info)[1])
    full = np.column_stack([np.ones(len(x)), x])
    beta, cov = fit(full)
    # The null keeps the full model's penalty (as logistf): maximise over the intercept.
    grid = beta[0] + np.linspace(-6, 6, 2401)
    null = max(penalised(np.full(len(y), a), full) for a in grid)
    return beta[1], math.sqrt(cov[1, 1]), max(0.0, 2 * (penalised(full @ beta, full) - null))


def honest_rows(rng):
    n = int(rng.integers(20, 80))
    x = rng.normal(size=n)
    y = (rng.random(n) < 1 / (1 + np.exp(-x * rng.normal(0, 1)))).astype(float)
    if 0 < y.sum() < n:
        b, se, lr = _firth(x, y)
        yield b, se, lr, stats.chi2.sf(lr, 1), None
    b, se, df = rng.normal(0, 1), rng.uniform(.1, .8), int(rng.integers(20, 300))
    t = b / se
    clusters = int(rng.integers(5, 30))
    yield b, se, t, 2 * stats.t.sf(abs(t), clusters - 1), df
    yield b, se, t, min(1.0, 3 * 2 * stats.t.sf(abs(t), df)), df
    yield b, se, t * t * rng.uniform(.7, 1.3), rng.random(), None


def test_property_honest_rows_are_never_flagged_undeclared():
    rng = np.random.default_rng(80)
    for _ in range(60):
        for b, se, statistic, p, df in honest_rows(rng):
            r = row(b=f"{b:.2f}", se=f"{max(se, .01):.2f}", statistic=f"{statistic:.2f}", p=f"= {p:.3f}", df=df)
            assert r.tier is Tier.NOT_CHECKABLE and len(r.notes) == 2
