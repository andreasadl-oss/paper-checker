"""When a t or F beside group summaries, and the p beside it, are tested
(ADR 0022): shared by independent-t, paired-t and one-way-anova.

A correct t or F printed beside the groups' means, SDs and ns may come from a
model that uses more than those: an ANCOVA, a two-way or repeated-measures
model, a paired or a post hoc test. Such a model has other degrees of
freedom. So:

- **t or F**: tested only if its printed df is that of a test the check
  computes. An exact df (n1 + n2 - 2, n - 1, N - k) must be equal. An
  approximate one (Welch, Brown-Forsythe) must fit the range recomputed from
  the SDs, and be printed with decimals or have its test named: a whole
  number below n1 + n2 - 2 may be an ANCOVA's too.
- **p**: tested only if it is declared the ordinary p of its test, and the
  test is known: by such a df beside the t or F or, for a p printed alone, by
  name (`test`). Beside a t or F without a df the name is not enough: the
  paper may name the t test and print an adjusted one here. If p is not
  tested, a note says what it fits (`dtacheck.ordinary_p`).
- **Another df than that of any test here, or `test` "other"**: nothing is tested.

The t (or F) and the p are compared apart, each with every test: a paper may
print Student's t beside Welch's p.

What the df cannot show: values analysed on another scale (logs). It is the
same as that of the raw values.

Pure: no I/O, no LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from dtacheck.errors import InputError
from dtacheck.ordinary_p import RESTS_ON_ORDINARY_P, looked_up
from dtacheck.recompute import Comparison, Method, PSettings, combined, compare
from dtacheck.reported import ANY_ROUNDING, Reported, ReportedP
from dtacheck.result import Note, Tier
from dtacheck.sidedness import Tail, one_sided_note

__all__ = ["OTHER", "PrintedDf", "checked_test", "judged_by_df", "printed_df"]

OTHER = "other"  # what `test` is for a test the check does not compute
_OTHER_MODELS = "an ANCOVA, a two-way or mixed model, a paired or a post hoc test"


@dataclass(frozen=True)
class PrintedDf:
    """A printed df, and the tests whose df it is (none: another model's)."""

    text: str
    of: tuple[str, ...]
    computed: str  # the df of every test, for the explanation


def _df(name: str, value: Reported) -> Reported:
    if value.is_percent:
        raise InputError(f"{name} is a number of degrees of freedom, not a percent (got {value.text!r})")
    if value.exact().lo <= 0:
        raise InputError(f"{name} is a number of degrees of freedom, so it must be above 0 (got {value.text!r})")
    return value


def printed_df(
    df: Mapping[str, Reported | None], *, exact: Mapping[str, int], approximate: Mapping[str, tuple[str, Method]],
    test: str | None, numerator: int | None = None,
) -> PrintedDf | None:
    """The tests whose df is printed; None if it is not (all) given. `df`: the
    one df by its input name, or for an F the numerator's, which must be
    `numerator`, then the denominator's. `exact`: test -> its df;
    `approximate`: test -> its name in `test`, and its df."""
    given = {name: _df(name, value) for name, value in df.items() if value is not None}
    if len(given) < len(df):
        return None
    *first, last = given.values()
    value = last.exact().lo
    of = [name for name, d in exact.items() if value == d]
    of += [name for name, (called, d) in approximate.items()
           if (last.decimals or test == called) and compare(last, {name: d}).matched]
    if any(d.exact().lo != numerator for d in first):
        of = []
    before = f"{numerator}, " if numerator is not None else ""
    computed = [f"{name} {before}{d}" for name, d in exact.items()]
    computed += [f"{name} {before}{d(Reported.conventional)}" for name, (_, d) in approximate.items()]
    return PrintedDf(", ".join(d.text for d in given.values()), tuple(of), "; ".join(computed))


def checked_test(test: str | None, choices: Sequence[str]) -> str | None:
    if test is not None and test not in choices:
        raise InputError(f"test must be one of {', '.join(choices)} (got {test!r})")
    return test


def judged_by_df(
    *, statistic: str, printed: Comparison | None, p: ReportedP | None, methods: Mapping[str, Method],
    family: Mapping[str, str], default: str, df: PrintedDf | None, df_inputs: tuple[str, ...], test: str | None,
    ordinary_p: bool, settings: PSettings, inputs: tuple[str, ...], source: str, misfit: str,
    sidedness: str | None = None, tail_of: Mapping[str, Tail] | None = None,
) -> dict[str, Any]:
    """The result fields of a check. `printed` is the t or F (`statistic`)
    compared with each test; `methods` give p, each by the test `family`
    names (with no t or F that fits, the ordinary p is that of `default`).
    `inputs` are the summaries, and `source` names them in the explanation;
    `misfit` ends it for a flag, after the values that fail."""
    def nothing(why: str) -> dict[str, Any]:
        return dict(tier=Tier.NOT_CHECKABLE, explanation=why)

    if test == OTHER:
        return nothing("The test was entered as other: one that this check does not compute, so nothing is tested.")
    if df is not None and not df.of:
        return nothing(
            f"The printed df ({df.text}) is not that of a test computed here ({df.computed}; one with decimals counts "
            f"only if it is printed with them, or its test is named). So the values may come from another model, such "
            f"as {_OTHER_MODELS}, or from other participants, and nothing is tested."
        )
    known = printed is not None and df is not None
    compared: dict[str, Comparison] = {}
    tested: dict[str, Comparison] = {}
    untested: list[str] = []
    if printed is not None:
        compared[statistic] = printed
        if known:
            tested[statistic] = printed
        else:
            untested.append(
                f"The {statistic} was not tested: its degrees of freedom were not entered ({', '.join(df_inputs)}), and "
                f"without them a correct {statistic} of another model, such as {_OTHER_MODELS}, would be flagged.")
    notes: tuple[Note, ...] = ()
    if p is not None:
        by_p = compare(p, methods)
        if ordinary_p and (known or printed is None and test is not None):
            tested["p"] = by_p
        else:
            fitting = printed.matched if printed is not None else ()
            by_p, note = looked_up(p, by_p, {n: m for n, m in methods.items() if family[n] in (fitting or (default,))})
            notes = (note,)
            untested.append(
                "The p was not tested: " + (
                    f"the {statistic} beside it has no degrees of freedom to show its test, and a correct p may be another model's."
                    if ordinary_p and printed is not None else
                    "the test it comes from was not entered (test), and a correct p may be another test's or model's."
                    if ordinary_p else
                    "it was not entered as the ordinary p of its test, and a correct p may be an exact, corrected or "
                    "adjusted one."))
        compared["p"] = by_p
    shown = combined(compared)
    if not tested:
        stated = (f"Recomputed from {source}: {shown.recomputed}; the paper reports {shown.reported}, which claims "
                  f"{shown.reported_interval}.")
        return dict(tier=Tier.NOT_CHECKABLE, explanation=" ".join([*untested, stated]), notes=notes, **shown.evidence())

    comparison = combined(tested)
    stated = (f"Recomputed from {source}, over all methods: {comparison.recomputed}; the paper reports "
              f"{comparison.reported}, which claims {comparison.reported_interval}"
              + (" (t compared without its sign)" if statistic == "t" and known else ""))
    failed = [name for name, c in tested.items() if c.tier is Tier.INFEASIBLE]
    names = ", ".join(m.method for m in comparison.methods_tried)
    explanation = {
        Tier.FEASIBLE: f"{stated}. Reproduced by: {', '.join(comparison.matched)}.",
        Tier.UNUSUAL_ROUNDING: (f"{stated}. Reproduced only if a value was {comparison.how_rounded}, "
                                f"by: {', '.join(comparison.matched)}."),
        Tier.INFEASIBLE: f"{stated}. No method tried ({names}) reproduces the reported {' and '.join(failed)}{misfit} "
                         f"under {ANY_ROUNDING}. This rests on the values being analysed as printed: check that the paper "
                         "does not say they were log-transformed.",
    }[comparison.tier]
    if "p" in failed:
        explanation += f" {RESTS_ON_ORDINARY_P}"
    gap = ""
    if "p" in tested:
        gap, p_notes = settings.notes(p, tested["p"].readings())
        notes = one_sided_note(sidedness, tested["p"].methods_tried, tail_of or {}) + p_notes
    return dict(
        tier=comparison.tier, explanation=" ".join([explanation, *untested]), notes=notes, threshold_gap=gap,
        inputs_tested=(*inputs, *(name.lower() for name in tested), *(df_inputs if known else ()),
                       *(("test",) if test is not None else ())),
        **shown.evidence(),
    )
