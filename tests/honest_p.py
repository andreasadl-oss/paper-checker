"""How an honest paper prints a p, and which sidedness a researcher enters,
for the property tests of the checks that read a p against a signed
statistic (z-or-q, statistic-to-p)."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP

import numpy as np

from dtacheck.reported import ReportedP
from rounding import round_float

__all__ = ["one_sided_note_expected", "printed_p", "sidedness", "stated_if_against_the_data", "true_p", "vacuous"]


def printed_p(p: float, rng: np.random.Generator) -> str:
    """p as a paper might print it, honestly, in one of the accepted forms."""
    rounded = round_float(p, int(rng.integers(1, 5)), str(rng.choice([ROUND_HALF_UP, ROUND_HALF_EVEN])))
    forms = [f"= {rounded}", f"p = {rounded}", f"≤ {rounded}", f">= {rounded}"]
    below = [t for t in ("0.001", "0.01", "0.05") if p < float(t)]
    if below:
        forms.append(f"< {below[0]}")
    if p >= 0.05:
        forms += ["n.s.", "> .05"]
    return forms[int(rng.integers(len(forms)))]


def vacuous(p_text: str) -> bool:
    """The claim allows every p: ">= 0.000" (a tiny p rounded to zero) or
    "≤ 1.0" (a p near 1 rounded up)."""
    return ReportedP(p_text).conventional() == ReportedP("<= 1").conventional()


def sidedness(rng: np.random.Generator) -> tuple[str, str | None]:
    """The test the authors ran (two-sided, greater or less) and what the
    researcher enters: nothing, or a statement true of that test."""
    truth = str(rng.choice(["two-sided", "greater", "less"]))
    statements = [None, "two-sided"] if truth == "two-sided" else [None, "one-sided", truth]
    return truth, statements[int(rng.integers(len(statements)))]


def stated_if_against_the_data(truth: str, entered: str | None, p: float) -> str | None:
    """A one-sided test whose data went the other way (p above .5) is tried
    only when the paper states one-sided: an honest paper that ran one
    says so, so the researcher enters it."""
    return truth if entered is None and truth != "two-sided" and p > 0.5 else entered


def true_p(truth: str, statistic: float, sf) -> float:
    """The p of the test the authors ran, from the signed statistic and its
    upper tail."""
    if truth == "two-sided":
        return min(1.0, 2 * float(sf(abs(statistic))))
    return float(sf(statistic if truth == "greater" else -statistic))


_RANK = {"rounded": 2, "only if truncated or rounded twice": 1, "no": 0}


def one_sided_note_expected(tried, two_sided, p_variant=lambda name: True) -> bool:
    """With nothing entered, the `one-sided-not-stated` note is expected
    when the best fit of the p variants (`p_variant(name)`) comes only from
    one-sided ones: no two-sided variant (`two_sided(name)`) fits as well."""
    ranks = [(_RANK[m.fit.value], two_sided(m.method)) for m in tried if p_variant(m.method)]
    best = max((rank for rank, _ in ranks), default=0)
    return best > 0 and not any(rank == best for rank, is_two in ranks if is_two)
