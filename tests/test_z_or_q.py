"""Tests for the Z and Q statistics against p (catalogue check #12).

Implements Heathers (2025) §4.2.7, "Other recalculable statistics" (p. 20):
"the most popular examples being the Q-value (pFDR) and good old-fashioned
Z scores", read together with §4.3 (p. 20), where StatCheck "recalculates
t, F, χ2, Z and Q values relative to their presented p-values and degrees
of freedom". §4.2.7 has no worked example, so every example below is
hand-worked, with its arithmetic in the comment. The book's "(pFDR)" gloss
is a possible slip: see docs/book-errata.md, entry 10.

    Z: p = 2 * (1 - Phi(|Z|)) two-sided, 1 - Phi(|Z|) one-sided
       (R: 2 * pnorm(abs(z), lower.tail = FALSE))
    Q: p = upper tail of chi-squared(df) at Q, as Cochran's Q
       (R: pchisq(q, df, lower.tail = FALSE)); with df = 2 the tail has the
       closed form exp(-Q / 2), which the Q examples use.

A printed statistic stands for its rounding interval, and both tails fall
as the statistic rises, so the interval of p runs from the tail at the top
of the statistic's interval to the tail at the bottom. Values below were
computed with SciPy (scipy.stats.norm.sf, scipy.stats.chi2.sf).
"""

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

import numpy as np
import pytest

from dtacheck.checks.z_or_q import check_z_or_q
from dtacheck.errors import InputError
from dtacheck.recompute import Fit
from dtacheck.reported import Reported, ReportedP
from dtacheck.result import Tier


def z_or_q(
    *, z: str | None = None, q: str | None = None, df: int | None = None, p: str | None = None,
    sidedness: str | None = None,
):
    return check_z_or_q(
        z=None if z is None else Reported(z),
        q=None if q is None else Reported(q),
        df=df,
        p=None if p is None else ReportedP(p),
        sidedness=sidedness,
    )


ONE, GREATER, LESS = "Z one-sided", "Z one-sided (greater)", "Z one-sided (less)"
NOTE = "one-sided-not-stated"


def notes(r):
    return [n.code for n in r.notes]


# --- Z: two-sided and one-sided ------------------------------------------------
# Z = 2.10 stands for Z in [2.095, 2.105]:
#   two-sided p = 2 tail: [2 * .0176457, 2 * .0180855] = [.035291, .036171]
#   one-sided in the data's direction, p = tail(|Z|): [.017646, .018085]
#   (entered as a direction: greater, Z > 0, p = tail(Z), the same here;
#   less, p = tail(-Z) = 1 - tail(Z): [.981915, .982354], the opposite tail)
# With nothing entered, two-sided and one-sided in the data's direction are
# tried, as the book reads a p. "p = .036" claims [.0355, .0365]: only the two-sided reading meets it. A
# two-sided reading fits, so sidedness did not decide anything: no note.
def test_z_two_sided_only():
    r = z_or_q(z="2.10", p="= .036")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == ("Z two-sided",)
    assert [(m.method, m.fit) for m in r.methods_tried] == [
        ("Z two-sided", Fit.ROUNDED),
        (ONE, Fit.NONE),
    ]
    assert r.methods_tried[0].recomputed == "0.03529 to 0.03618"
    assert r.inputs_tested == ("z", "p")
    assert r.notes == ()


# "p = .018" claims [.0175, .0185]: only the one-sided reading meets it.
# Nothing was entered about sidedness, so the result keeps its tier and
# carries the note.
def test_z_one_sided_only_carries_a_note():
    r = z_or_q(z="2.10", p="= .018")
    assert r.tier is Tier.FEASIBLE
    assert r.matched == (ONE,)
    assert r.methods_tried[1].recomputed == "0.01764 to 0.01809"
    assert notes(r) == [NOTE]
    assert "check the paper's methods" in r.notes[0].text


# The opposite tail: "p = .982" ([.9815, .9825]) would be a one-sided test
# whose data point against its hypothesis. A paper that ran one has to say
# so: with nothing entered it is not tried, and the p is flagged (no note:
# no reading fits). Entered as one-sided (or "less"), it fits.
def test_z_opposite_tail_only_when_stated():
    r = z_or_q(z="2.10", p="= .982")
    assert r.tier is Tier.INFEASIBLE
    assert r.notes == ()
    assert z_or_q(z="2.10", p="= .982", sidedness="one-sided").tier is Tier.FEASIBLE
    assert z_or_q(z="2.10", p="= .982", sidedness="less").tier is Tier.FEASIBLE


# The note and the tier are independent: "p = .017" claims [.0165, .0175],
# just below the one-sided range; truncated, [.017, .018), it meets it.
# Tier 2, with the note.
def test_z_one_sided_truncated_is_tier_two_with_a_note():
    r = z_or_q(z="2.10", p="= .017")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert notes(r) == [NOTE]


# Declared two-sided: a p that fits only one-sided is not the stated
# test's p. Flagged, and no note (the paper did say).
@pytest.mark.parametrize("p", ["= .018", "= .982"])
def test_z_declared_two_sided_flags_a_one_sided_p(p):
    r = z_or_q(z="2.10", p=p, sidedness="two-sided")
    assert r.tier is Tier.INFEASIBLE
    assert [m.method for m in r.methods_tried] == ["Z two-sided"]
    assert r.notes == ()


def test_z_declared_two_sided_accepts_a_two_sided_p():
    r = z_or_q(z="2.10", p="= .036", sidedness="two-sided")
    assert r.tier is Tier.FEASIBLE
    assert r.notes == ()


# Declared one-sided without a direction: both tails, no note, and a
# two-sided p no longer fits.
@pytest.mark.parametrize("p, tier", [
    ("= .018", Tier.FEASIBLE),
    ("= .982", Tier.FEASIBLE),
    ("= .036", Tier.INFEASIBLE),
])
def test_z_declared_one_sided(p, tier):
    r = z_or_q(z="2.10", p=p, sidedness="one-sided")
    assert r.tier is tier
    assert [m.method for m in r.methods_tried] == [GREATER, LESS]
    assert r.notes == ()


# A stated direction: only that tail. A Z printed with a minus sign gives
# the direction: Z = -2.10 tested for "less" gives p = .018, for "greater"
# .982, so ".018" is then infeasible.
@pytest.mark.parametrize("z, sidedness, p, tier", [
    ("-2.10", "less", "= .018", Tier.FEASIBLE),
    ("-2.10", "less", "= .982", Tier.INFEASIBLE),
    ("-2.10", "greater", "= .982", Tier.FEASIBLE),
    ("-2.10", "greater", "= .018", Tier.INFEASIBLE),
])
def test_z_declared_direction(z, sidedness, p, tier):
    r = z_or_q(z=z, p=p, sidedness=sidedness)
    assert r.tier is tier
    assert len(r.methods_tried) == 1
    assert notes(r) == (["fits-opposite-direction"] if tier is Tier.INFEASIBLE and sidedness in ("greater", "less") else [])


# A Z printed without a sign may be |Z| (a DeLong Z's sign depends on which
# AUC came first, and software often prints |Z|), so it does not give the
# direction: each stated tail holds both the small p and the opposite one,
# p = .018 or .982 (never a value between). Only a minus sign sets it.
@pytest.mark.parametrize("z", ["2.10", "+2.10"])
@pytest.mark.parametrize("sidedness", ["greater", "less"])
def test_z_without_a_minus_leaves_the_direction_open(z, sidedness):
    for p in ("= .018", "= .982"):
        assert z_or_q(z=z, p=p, sidedness=sidedness).tier is Tier.FEASIBLE
    r = z_or_q(z=z, p="= .500", sidedness=sidedness)
    assert r.tier is Tier.INFEASIBLE
    assert r.methods_tried[0].recomputed == "0.01764 to 0.01809 or 0.9819 to 0.9824"


# The sign of Z matters only for a stated direction: two-sided, or with
# nothing entered, "-2.10" fits ".036" as "2.10" does. The typographic
# minus is accepted.
@pytest.mark.parametrize("z", ["-2.10", "−2.10", "+2.10"])
def test_z_sign_does_not_matter_two_sided(z):
    r = z_or_q(z=z, p="= .036")
    assert r.tier is Tier.FEASIBLE
    assert r.reported == "= .036"
    assert z_or_q(z=z, p="= .036", sidedness="two-sided").tier is Tier.FEASIBLE


# A sidedness with no p to test changes nothing and is not an error.
def test_z_sidedness_without_p_is_not_checkable():
    assert z_or_q(z="2.10", sidedness="greater").tier is Tier.NOT_CHECKABLE


# Z = 1.96, the textbook value: |Z| in [1.955, 1.965] gives two-sided p in
# [.049414, .050583], so "p = .05" ([.045, .055]) and "p < .05" ([0, .05])
# both fit; one-sided p in [.024707, .025292], so "p = .025" fits too.
@pytest.mark.parametrize("p", ["= .05", "< .05", "= .050", "= .025"])
def test_z_196(p):
    assert z_or_q(z="1.96", p=p).tier is Tier.FEASIBLE


# Z = 3.50: |Z| in [3.495, 3.505], two-sided p in [.000457, .000474]:
# "< .001" fits, "= .000" ([0, .0005]) fits.
@pytest.mark.parametrize("p", ["< .001", "= .000"])
def test_z_tiny_p(p):
    assert z_or_q(z="3.50", p=p).tier is Tier.FEASIBLE


# "p = .010" ([.0095, .0105]) is below both readings; truncated, [.010,
# .011), it is too. Infeasible, with both ranges shown next to the claim.
# No reading fits, so sidedness did not decide it: no note.
def test_z_infeasible():
    r = z_or_q(z="2.10", p="= .010")
    assert r.tier is Tier.INFEASIBLE
    assert r.matched == ()
    assert r.reported_interval == "0.0095 to 0.0105"
    assert r.recomputed == "0.01764 to 0.03618"
    assert r.notes == ()
    # The explanation names each reading's range, not one span over both.
    assert "0.03529 to 0.03618 two-sided, 0.01764 to 0.01809 one-sided" in r.explanation


# "p = .03" claims [.025, .035] rounded: the two-sided low end .035291 is
# just above it, the one-sided range far below. Truncated, "= .03" claims
# [.03, .04), which the two-sided range meets: p = .0353 cut to two
# decimals is .03. Unusual rounding (tier 2), not a flag.
def test_z_truncated_p_is_tier_two():
    r = z_or_q(z="2.10", p="= .03")
    assert r.tier is Tier.UNUSUAL_ROUNDING
    assert r.matched == ("Z two-sided",)
    assert r.methods_tried[0].fit is Fit.TRUNCATED


# Z printed "0" stands for [-0.5, 0.5], i.e. |Z| in [0, 0.5]: two-sided p in
# [.617, 1], one-sided [.3085, .5]. "p = .80" fits. "p = .20" fits only if
# truncated: Z = 0.83 truncates to "0" and gives one-sided p = .2033, which
# truncates to ".20" (truncated Z, |Z| in [0, 1), reaches one-sided p down
# to .1587). Tier 2. "p = .10" ([.095, .105], truncated [.10, .11)) is
# below .1587 either way: tier 1.
def test_z_rounded_to_zero():
    assert z_or_q(z="0", p="= .80").tier is Tier.FEASIBLE
    assert z_or_q(z="0", p="= .20").tier is Tier.UNUSUAL_ROUNDING
    assert z_or_q(z="0", p="= .10").tier is Tier.INFEASIBLE


# --- Q: upper tail of chi-squared(df) ---------------------------------------------
# Q(2) = 6.00 stands for [5.995, 6.005]; p = exp(-Q/2) over that interval is
# [exp(-3.0025), exp(-2.9975)] = [.049663, .049912].
#   "= .050" ([.0495, .0505]): fits.  "< .05": fits.
#   "= .049" ([.0485, .0495]): no; truncated [.049, .050): yes -> tier 2.
#   "= .060" ([.0595, .0605]): no; truncated [.060, .061): no -> tier 1.
#   "n.s." ([.05, 1]): no -> tier 1.
@pytest.mark.parametrize("p, tier", [
    ("= .050", Tier.FEASIBLE),
    ("< .05", Tier.FEASIBLE),
    ("= .049", Tier.UNUSUAL_ROUNDING),
    ("= .060", Tier.INFEASIBLE),
    ("n.s.", Tier.INFEASIBLE),
])
def test_q_df_two(p, tier):
    assert z_or_q(q="6.00", df=2, p=p).tier is tier


# Q has one reading, so "two-sided" may be entered and changes nothing;
# the note is never set.
def test_q_two_sided_and_no_note():
    assert z_or_q(q="6.00", df=2, p="= .050", sidedness="two-sided").tier is Tier.FEASIBLE
    assert z_or_q(q="6.00", df=2, p="= .050").notes == ()


def test_q_evidence():
    r = z_or_q(q="6.00", df=2, p="= .050")
    assert r.matched == ("Q upper tail",)
    assert r.recomputed == "0.04966 to 0.04992"
    assert r.inputs_tested == ("q", "df", "p")
    assert "Q(2) = 6.00" in r.explanation


# The df matters: Q = 6.00 with df = 5 has p near .31, so ".050" is
# infeasible there. And Q(5) = 11.07 ([11.065, 11.075], p in [.049913,
# .050106]) is the 5% critical value: "= .05" fits.
def test_q_uses_the_given_df():
    assert z_or_q(q="6.00", df=5, p="= .050").tier is Tier.INFEASIBLE
    assert z_or_q(q="11.07", df=5, p="= .05").tier is Tier.FEASIBLE


# With one df, Q = Z^2: Q(1) = 3.841 ([3.8405, 3.8415]) gives p in
# [.049999, .050029], which "= .0500" ([.04995, .05005]) meets.
def test_q_with_one_df_is_z_squared():
    assert z_or_q(q="3.841", df=1, p="= .0500").tier is Tier.FEASIBLE


# --- Not checkable -------------------------------------------------------------------
# No statistic, no p, or a p claim every p meets: nothing is tested.
@pytest.mark.parametrize("kwargs", [
    dict(p="= .05"),
    dict(),
    dict(z="2.10"),
    dict(q="6.00", df=2),
    dict(z="2.10", p="> 0"),
])
def test_not_checkable(kwargs):
    r = z_or_q(**kwargs)
    assert r.tier is Tier.NOT_CHECKABLE
    assert r.inputs_tested == ()
    assert r.explanation


# --- Input errors -----------------------------------------------------------------------
@pytest.mark.parametrize("kwargs, message", [
    (dict(z="2.10", q="6.00", df=2, p="= .05"), "either"),
    (dict(q="6.00", p="= .05"), "df"),
    (dict(z="2.10", df=2, p="= .05"), "df"),
    (dict(q="6.00", df=0, p="= .05"), "at least 1"),
    (dict(q="6.00", df=True, p="= .05"), "whole number"),
    (dict(q="6.00", df=2.0, p="= .05"), "whole number"),
    (dict(q="-1.5", df=2, p="= .05"), "negative"),
    (dict(q="6%", df=2, p="= .05"), "percent"),
    (dict(z="2.1%", p="= .05"), "percent"),
    (dict(z="2.10", p="= .05", sidedness="both"), "sidedness must be one of"),
    # Q is an upper tail of chi-squared: it has no direction and no one-sided reading.
    (dict(q="6.00", df=2, p="= .05", sidedness="greater"), "does not apply"),
    (dict(q="6.00", df=2, p="= .05", sidedness="less"), "does not apply"),
    (dict(q="6.00", df=2, p="= .05", sidedness="one-sided"), "does not apply"),
])
def test_input_errors(kwargs, message):
    with pytest.raises(InputError, match=message):
        z_or_q(**kwargs)


def test_experimental():
    assert z_or_q(z="2.10", p="= .036").experimental is True


# =============================================================================
# Property: honest Z / Q and p, conventionally rounded, never flag; the
# one-sided note appears exactly when nothing was entered and no two-sided
# reading fits
# =============================================================================
def _rounded(x: float, decimals: int, mode: str) -> str:
    return str(Decimal(x).quantize(Decimal(1).scaleb(-decimals), rounding=mode))


def _printed_p(p: float, rng: np.random.Generator) -> str:
    """p as a paper might print it, honestly, in one of the accepted forms."""
    rounded = _rounded(p, int(rng.integers(1, 5)), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
    forms = [f"= {rounded}", f"p = {rounded}", f"≤ {rounded}", f">= {rounded}"]
    below = [t for t in ("0.001", "0.01", "0.05") if p < float(t)]
    if below:
        forms.append(f"< {below[0]}")
    if p >= 0.05:
        forms += ["n.s.", "> .05"]
    return forms[int(rng.integers(len(forms)))]


def _vacuous(p_text: str) -> bool:
    """The claim allows every p: ">= 0.000" (a tiny p rounded to zero) or
    "≤ 1.0" (a p near 1 rounded up)."""
    return ReportedP(p_text).conventional() == ReportedP("<= 1").conventional()


def _sidedness(rng: np.random.Generator) -> tuple[str, str | None]:
    """The test the authors ran (two-sided, greater or less) and what the
    researcher enters: nothing, or a statement true of that test."""
    truth = str(rng.choice(["two-sided", "greater", "less"]))
    statements = [None, "two-sided"] if truth == "two-sided" else [None, "one-sided", truth]
    return truth, statements[int(rng.integers(len(statements)))]


def _stated_if_against_the_data(truth: str, entered: str | None, p: float) -> str | None:
    """A one-sided test whose data went the other way (p above .5) is tried
    only when the paper states one-sided: an honest paper that ran one
    says so, so the researcher enters it."""
    return truth if entered is None and truth != "two-sided" and p > 0.5 else entered


def _true_p(truth: str, statistic: float, sf) -> float:
    if truth == "two-sided":
        return min(1.0, 2 * float(sf(abs(statistic))))
    return float(sf(statistic if truth == "greater" else -statistic))


def test_property_honest_z_and_p_never_flag():
    from scipy import stats

    rng = np.random.default_rng(20261215)
    for _ in range(1500):
        # A Z test from data: a difference in means over its known SE.
        n1, n2 = (int(x) for x in rng.integers(5, 200, size=2))
        effect = rng.choice([0.0, 0.2, 0.5, 1.5])
        a, b = rng.normal(effect, 1.0, size=n1), rng.normal(0.0, 1.0, size=n2)
        z = float((a.mean() - b.mean()) / np.sqrt(1 / n1 + 1 / n2))
        truth, entered = _sidedness(rng)
        p = _true_p(truth, z, stats.norm.sf)
        entered = _stated_if_against_the_data(truth, entered, p)
        z_text = _rounded(z, int(rng.integers(0, 4)), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
        p_text = _printed_p(p, rng)
        r = check_z_or_q(z=Reported(z_text), p=ReportedP(p_text), sidedness=entered)
        case = (z, p, z_text, p_text, truth, entered)
        if _vacuous(p_text):
            assert r.tier is Tier.NOT_CHECKABLE, case
            continue
        assert r.tier is Tier.FEASIBLE, case
        expect_note = entered is None and "Z two-sided" not in r.matched
        assert notes(r) == ([NOTE] if expect_note else []), case
        # Entered the wrong way round: flagged only with the note
        # that the other direction fits.
        if truth != "two-sided":
            wrong = "less" if truth == "greater" else "greater"
            flipped = check_z_or_q(z=Reported(z_text), p=ReportedP(p_text), sidedness=wrong)
            assert flipped.tier is not Tier.INFEASIBLE or notes(flipped) == ["fits-opposite-direction"], case


def test_property_honest_q_and_p_never_flag():
    from scipy import stats

    rng = np.random.default_rng(20261216)
    for _ in range(1500):
        # Cochran's Q of k study estimates with their SEs: df = k - 1.
        k = int(rng.integers(2, 30))
        se = rng.uniform(0.05, 1.0, size=k)
        tau = rng.choice([0.0, 0.1, 0.5])
        y = rng.normal(0.0, np.sqrt(se**2 + tau**2))
        w = 1 / se**2
        q = float(np.sum(w * (y - np.sum(w * y) / np.sum(w)) ** 2))
        p = float(stats.chi2.sf(q, k - 1))
        q_text = _rounded(q, int(rng.integers(0, 4)), rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN]))
        p_text = _printed_p(p, rng)
        r = check_z_or_q(q=Reported(q_text), df=k - 1, p=ReportedP(p_text))
        expected = Tier.NOT_CHECKABLE if _vacuous(p_text) else Tier.FEASIBLE
        assert r.tier is expected, (q, p, q_text, p_text, k)


# --- A stated direction against the data -----------------------------------
# Z = -2.10 with "p = .018" fits one-sided less ([.01764, .01809]). Entered
# as "greater", the tail is .982: flagged, as it should be (the stated
# direction is contradicted). The flag stays, but a note says that the
# other direction fits: the likely cause is a reversed ordering. (An
# unsigned Z leaves the direction open, so there both directions fit.)
def test_stated_direction_against_the_data_keeps_the_flag_with_a_note():
    r = z_or_q(z="-2.10", p="= .018", sidedness="greater")
    assert r.tier is Tier.INFEASIBLE
    assert notes(r) == ["fits-opposite-direction"]
    assert "other way round" in r.notes[0].text


# No note when the other direction does not fit either ("p = .30"), nor when
# the stated direction fits, nor for a direction that was not stated.
@pytest.mark.parametrize("p, sidedness", [
    ("= .30", "less"), ("= .30", "greater"), ("= .018", "less"),
    ("= .30", None), ("= .30", "one-sided"), ("= .30", "two-sided"),
])
def test_no_opposite_direction_note(p, sidedness):
    assert "fits-opposite-direction" not in notes(z_or_q(z="-2.10", p=p, sidedness=sidedness))
