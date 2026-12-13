"""Direct tests of reported-value reading, only for printed forms that no
check exercises yet (spec: Testing Decisions). Everything else is tested
through the checks that use it.

Negative values: no check in ticket 01 takes one, but later checks (t, Z,
regression coefficients) will.
"""

from fractions import Fraction

from dtacheck.reported import Reported


# "-1.2" claims one decimal, so a unit is 0.1.
# Conventional rounding: [-1.25, -1.15], both ends closed (exact halves can
# round either way).
# Truncation towards zero: -1.29... truncates to -1.2, -1.3 does not, and
# -1.2 itself does, so (-1.3, -1.2].
def test_negative_value_intervals():
    r = Reported("-1.2")
    conv = r.conventional()
    assert (conv.lo, conv.hi) == (Fraction("-1.25"), Fraction("-1.15"))
    assert Fraction("-1.25") in conv and Fraction("-1.15") in conv
    trunc = r.truncated()
    assert Fraction("-1.2") in trunc
    assert Fraction("-1.29") in trunc
    assert Fraction("-1.3") not in trunc
    assert Fraction("-1.19") not in trunc


# Papers typeset the minus sign as U+2212 or an en dash; both mean "-".
def test_typographic_minus_signs():
    for text in ("−1.2", "–1.2"):
        assert Reported(text).conventional() == Reported("-1.2").conventional()
