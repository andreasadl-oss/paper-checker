"""Direct tests of reported-value reading, only for printed forms that no
check exercises yet (spec: Testing Decisions). Everything else is tested
through the checks that use it.

Negative values: no check in ticket 01 takes one, but later checks (t, Z,
regression coefficients) will.
"""

from fractions import Fraction

import pytest

from dtacheck.reported import Interval, Reported, ReportedP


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


# --- Rounded twice, and the whole unusual reading (issue #76, ADR 0003) ---------------
# The first rounding keeps one extra decimal and moves the value by at most
# half of a tenth of a unit, the second by at most half a unit: .05 + .5 =
# .55 units either way, both ends closed. With more extra decimals the first
# step moves it less (two: .005), so that is inside.
# "93.9%", unit .1%: [93.845%, 93.955%]. 93.846 -> 93.85 -> 93.9, and at the
# end itself 93.845 -> 93.85 -> 93.9 (halves up). 93.8449 -> 93.84 -> 93.8.
# Up: 93.955 -> 93.95 -> 93.9 (halves down); 93.956 -> 93.96 -> 94.0.
def test_rounded_twice_reaches_055_units_either_way():
    twice = Reported("93.9%").rounded_twice()
    assert twice == Interval(Fraction("0.93845"), Fraction("0.93955"))
    assert Fraction("0.93846") in twice and Fraction("0.93845") in twice and Fraction("0.93955") in twice
    assert Fraction("0.938449") not in twice and Fraction("0.93956") not in twice


# Integers: "1" is [.45, 1.55] (.45 -> .5 -> 1; 1.55 -> 1.5 -> 1, halves
# down). Three roundings in a row (.445 -> .45 -> .5 -> 1) are not accepted.
# "0" is [-.55, .55]; "-1.2" is [-1.255, -1.145]; "0.50" keeps its two
# decimals: [.4945, .5055].
@pytest.mark.parametrize("text, lo, hi", [
    ("1", "0.45", "1.55"), ("0", "-0.55", "0.55"), ("-1.2", "-1.255", "-1.145"), ("0.50", "0.4945", "0.5055"),
])
def test_rounded_twice_by_sign_and_precision(text, lo, hi):
    assert Reported(text).rounded_twice() == Interval(Fraction(lo), Fraction(hi))


# Rounded, truncated or rounded twice, as one interval: truncation reaches
# further from zero (a whole unit, open), rounding twice further towards it.
# "1": [.45, 2); "0": [-.55, 1); "-1.2": (-1.3, -1.145]. "-0.0" was printed
# negative: (-.1, .055].
@pytest.mark.parametrize("text, expected", [
    ("1", Interval(Fraction("0.45"), Fraction(2), True, False)),
    ("0", Interval(Fraction("-0.55"), Fraction(1), True, False)),
    ("-1.2", Interval(Fraction("-1.3"), Fraction("-1.145"), False, True)),
    ("-0.0", Interval(Fraction("-0.1"), Fraction("0.055"), False, True)),
])
def test_unusual_is_the_union(text, expected):
    assert Reported(text).unusual() == expected


# A mix of the two steps stays inside: for "1", rounding to one decimal and
# then truncating takes 1.949 (-> 1.9 -> 1) but not 1.95 (-> 2.0), and .95
# (-> 1.0 -> 1); truncating and then rounding takes .5 and 1.499 (-> 1.4),
# and with halves down 1.599 (-> 1.5 -> 1).
def test_unusual_holds_a_rounding_mixed_with_a_truncation():
    unusual = Reported("1").unusual()
    assert all(Fraction(x) in unusual for x in ("0.5", "0.95", "1.499", "1.599", "1.949"))


# p: an "=" value as any number, limited to [0, 1]. "= .000" rounded twice
# reaches .00055 (.00055 -> .0005 -> .000, halves down); truncated, .001.
# "= 1.00": [.9945, 1].
# "<=" and ">=" print a rounded number: "≤ .05" rounded twice reaches .0555
# (unit .01), "≥ .05" starts at .0445. "<" and ">" state a threshold exactly.
@pytest.mark.parametrize("text, twice, unusual", [
    ("= .032", Interval(Fraction("0.03145"), Fraction("0.03255")), Interval(Fraction("0.03145"), Fraction("0.033"), True, False)),
    ("= .000", Interval(Fraction(0), Fraction("0.00055")), Interval(Fraction(0), Fraction("0.001"), True, False)),
    ("= 1.00", Interval(Fraction("0.9945"), Fraction(1)), Interval(Fraction("0.9945"), Fraction(1))),
    ("≤ .05", Interval(Fraction(0), Fraction("0.0555")), Interval(Fraction(0), Fraction("0.0555"))),
    (">= .05", Interval(Fraction("0.0445"), Fraction(1)), Interval(Fraction("0.0445"), Fraction(1))),
    ("< .05", Interval(Fraction(0), Fraction("0.05")), Interval(Fraction(0), Fraction("0.05"))),
    ("> .05", Interval(Fraction("0.05"), Fraction(1)), Interval(Fraction("0.05"), Fraction(1))),
    ("n.s.", Interval(Fraction("0.05"), Fraction(1)), Interval(Fraction("0.05"), Fraction(1))),
])
def test_p_rounded_twice(text, twice, unusual):
    p = ReportedP(text)
    assert (p.rounded_twice(), p.unusual()) == (twice, unusual)
