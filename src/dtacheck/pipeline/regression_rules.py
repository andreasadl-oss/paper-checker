"""The rules on regression rows, for `regression` (issue #80; ADR 0023):
what the paper calls the statistic, and whether p is its ordinary p.

**`statistic-name`** (`statistic_name`). The label is what stands before the
value ("t(96) = 2.48", "Wald χ² = 6.13"), or else a header of its column ("t value",
"Wald"). It must say t, z or Wald and nothing more that the rule does not
know: "Statistic", "χ²", "F", "t/z" and a Wald χ² with several df declare
nothing (`no-pattern`). Every place that prints the statistic must give the
same name (`methods-differ`). It stops if the row's own table or sentence speaks of
a statistic that is not the printed B / SE (`not-b-over-se`): likelihood ratio, Firth or
penalised, bootstrapped, a standardised coefficient.

**`ordinary-p`** (`ordinary_p`; the name as in ordinary_p.py). Declared if the
statistic has such a name, or if the paper names the test of its models as
Wald's, or as a t or z test *of the coefficients*, at the p or under a methods title. A
"t test" alone is one of two groups. What stops it (`p-changed`):

- anywhere in the paper: what stops it for a test's t or Z (ordinary_p.py,
  named_test.py); a likelihood-ratio or score test, an analysis of deviance; Firth's or another
  penalised likelihood; robust, clustered or bootstrapped standard errors; a
  mixed model or multiple imputation (their df are not the residual df). A
  diagnostic likelihood ratio (LR+, "positive") is none of these;
- at the p: adjusted, corrected, weighted, for trend, of an interaction.
  "Adjusted" over an odds ratio or a model is not about p.

The test the paper names also serves a row without a statistic, or with an
unknown label; not one of F, or of a χ² printed with its df (`no-pattern`).
"""

from __future__ import annotations

import re

from dtacheck.pipeline.named_test import CHANGED_ANYWHERE, said, stated
from dtacheck.pipeline.ordinary_p import ORDINARY_P, OTHER_P
from dtacheck.pipeline.rules import Declaration, Declared, NotDeclared, stopped
from dtacheck.pipeline.words import Paper, flat
from dtacheck.schema.provenance import Verified
from dtacheck.schema.record import CellPointer, Pointer, RegressionRow

__all__ = ["STATISTIC_NAME", "row_ordinary_p", "statistic_name"]

STATISTIC_NAME = "statistic-name"

_CHI = r"(?:chi[- ]?(?:squared?|2|\^2)|[χx] ?(?:2|²|\^2))"
_KIND = r"(?:values?|statistics?|stat\.?|scores?|ratios?|tests?)"
_T_OR_Z = rf"(?P<name>[tz])(?:[- ]?{_KIND})?"
_WALD = rf"(?P<wald>wald)(?:'s)?(?:[- ]?(?:{_KIND}|{_CHI}|[zt](?!\w)))*"
# A header without its brackets: "t (96)", "Wald (χ²)".
_HEADER = re.compile(rf"(?i)(?:{_T_OR_Z}(?: (?:df ?=? ?)?\d*)?|{_WALD}(?: (?:df ?= ?)?1)?) ?[*†‡§]*")
_BEFORE = re.compile(
    rf"(?i)(?<![\w/-])(?:{_T_OR_Z}(?: ?\( ?(?:df ?= ?)?[\d.]+ ?\)|(?<=t)\d{{1,4}})?|{_WALD}(?: ?\( ?(?:df ?= ?)?1(?:, ?n ?= ?\d+)? ?\))?)"
    r"\s*(?:=|:|of|was|is)?\s*$")
_LAST_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)\D*$")
# A label that rules out one df, or says Wald in a way the rule does not know.
_SEVERAL_DF = re.compile(r"\bF\b|(?i:\bwald\b)|\( ?(?i:df ?= ?)?\d")

# A likelihood ratio is one of a test of the model, unless its sentence says that it is a diagnostic one, or speaks of
# "likelihood ratios" and of no model, test or p.
_OF_A_MODEL = r"(?:tests?|testing|comparisons?|statistics?|criteri(?:on|a)|p|p[- ]?values?|models?|deviance|significance|predictors?|coefficients?|variables?)\b"
_LIKELIHOOD = (
    r"\blikelihood[- ]ratios?(?:[- ]based)? (?:\(\w+\) )?(?:tests?\b|statistics?\b|comparisons?\b|criteri|p\b|chi|[χx] ?[2²])|"
    r"\bLR[- ](?:tests?\b|statistics?\b|p\b|chi|[χx] ?[2²]|based)|\bLRTs?\b|"
    r"\A(?!.*(?:\b(?:positive|negative|diagnostic|pooled|summary|sensitivit\w+|specificit\w+|predictive|(?:pre|post)-?test)\b|\bLR ?[+-]|\blikelihood ratio (?:\(\w+\) )?(?:was|of|=) ?\d))"
    rf"(?:.*\blikelihood[- ]ratio\b|(?=.*\b{_OF_A_MODEL}).*\blikelihood[- ]ratios\b)|"
    # Not one printed as the fit of the model ("deviance = 240.1").
    r"\b(?:deviance|log[- ]?likelihood|2 ?LL)\b(?! ?(?:=|:|was|is|of)? ?-?\d)|\btype[- ](?:III|II|I|3|2|1) (?:tests?|analys|sums?)\b|\bnested models?|"
    r"\bprofiled? (?:penali[sz]ed )?(?:log[- ])?likelihood|\bfirth|\bpenali[sz]ed|\bbias[- ]reduced|\bridge\b|\blasso\b|"
    r"\belastic[- ]net|\bscore (?:tests?|statistics?|chi)\b|\brao'?s? score")
_BOOTSTRAP = r"|\bbootstrap"
_ANYWHERE = re.compile(
    r"(?i)" + _LIKELIHOOD + _BOOTSTRAP +
    r"|\bnest(?:ed|ing)\b(?! case)|\bheterosc?k?edastic|\bHC[0-3]\b|\bnewey|\b(?:standard errors?|SEs?|variances?) (?:\w+ ){0,3}robust|"
    r"\bdegrees? of freedom (?:were|was|are|is|equal\w*|based)\b|\bREML\b|\brestricted maximum|\bexact (?:conditional |logistic )|"
    r"\bcluster|\bsandwich|\bhuber|\brobust (?:standard|SEs?\b|s\.e|variance|covariance|error|estimat|regression|inference|wald|logistic|linear|poisson)|"
    r"\bjack-?knife|\bmixed[- ](?:effects?|models?|linear|logistic|regression)|\brandom[- ](?:effects?|intercepts?|slopes?)|\bmultilevel|"
    r"\bhierarchical|\bkenward|\bmultipl[ey][- ]imput|\brubin'?s? rule|\bbayes|\bpermutation|\bsurvey[- ]weight")
_NOT_B_OVER_SE = re.compile("(?i)" + _LIKELIHOOD + _BOOTSTRAP + r"|\bstandardi[sz]ed\b|\bstd\.? (?:β|beta|b\b|coef)")
_AT_THE_P = re.compile(
    r"(?i)\bp[- ]?(?:values?)?[ ,]*[(\[]?adj|\badj\w*\.? p\b|\bq[- ]?values?\b|(?<!un)(?<!un-)\bcorrected\b|\btrends?\b|\binteraction\b|\bweighted\b|"
    r"\bstratified|\bsimulated")
# The test of a model's coefficients, by name.
_MODEL_TEST = re.compile(
    rf"(?i)\bwald(?:'s)?(?:[- ]type)?[- ](?:{_KIND}\b|{_CHI}|p\b|[zt]\b)|"
    r"\b[tz][- ]tests? (?:of|on|for) (?:the |each |individual |regression |model )*(?:coefficients?|parameters?|slopes?)\b|"
    r"\b(?:coefficients?|slopes?)\b[^.;,]{0,40}\b(?:with|by|using) (?:an? |the |two-(?:sided|tailed) |student'?s )*[tz][- ]?tests?\b")


def _headers(o: Verified) -> list[str]:
    return [flat(h).strip() for h in o.around.column_headers] if o.around else []


def _label(o: Verified, paper: Paper) -> tuple[str | None, str, Pointer]:
    """The name of a printed statistic ("t", "z", "wald" or none), the words
    looked at, and where they stand."""
    s = paper.at(o)
    found = flat(o.found)
    number = _LAST_NUMBER.search(found)
    before = s.text[:max(o.start - s.start, 0)] + (found[:number.start()] if number else "")
    if m := _BEFORE.search(before):
        return (m["name"] or m["wald"]).lower(), m[0].strip(), o.source
    headers = _headers(o)
    for h in headers:
        if m := _HEADER.fullmatch(re.sub(r"\s+", " ", re.sub(r"[()\[\],]", " ", h)).strip()):
            assert isinstance(o.source, CellPointer)
            place = next((n.source for ring in paper.around(o) for n in ring if n.text.strip() == h), o.source)
            return (m["name"] or m["wald"]).lower(), h, place
    return None, headers[-1] if headers else before[-40:].strip(), o.source


def _at(o: Verified, paper: Paper, pattern: re.Pattern[str]) -> str:
    """The words around a value (its table, or its sentence) that match."""
    rings = paper.around(o)
    if o.source.kind != "cell":
        rings = rings[:1]
    return next((n.text for ring in rings for n in ring if pattern.search(n.text)), "")


def statistic_name(row: RegressionRow[Verified], paper: Paper) -> Declaration | None:
    """`statistic_name`: t, z or Wald, if every place that prints the
    statistic calls it that."""
    if not row.statistic:
        return None
    labels = [_label(o, paper) for o in row.statistic]
    if unknown := [words for name, words, _ in labels if name is None]:
        return stopped(STATISTIC_NAME, "no-pattern", repr(unknown[0]))
    if len({name for name, _, _ in labels}) > 1:
        return stopped(STATISTIC_NAME, "methods-differ", ", ".join(repr(words) for _, words, _ in labels))
    for o in (*row.statistic, *row.coefficient, *row.se):
        if words := _at(o, paper, _NOT_B_OVER_SE):
            return stopped(STATISTIC_NAME, "not-b-over-se", repr(words))
    return Declared(STATISTIC_NAME, {"statistic_name": labels[0][0]},
                    {"statistic_name": tuple(dict.fromkeys(place for _, _, place in labels))})


def row_ordinary_p(row: RegressionRow[Verified], paper: Paper) -> Declaration | None:
    """`ordinary_p`, for the p of a regression row."""
    if not row.p:
        return None
    name = statistic_name(row, paper)
    if isinstance(name, Declared):
        places = name.places["statistic_name"]
    else:
        if isinstance(name, NotDeclared) and name.blocker == "not-b-over-se":
            return stopped(ORDINARY_P, "p-changed", name.detail)
        places = tuple(dict.fromkeys(s.source for s, _ in stated(paper, _MODEL_TEST)
                                     if paper.paper_wide(s) or any(paper.about(s, o) for o in row.p)))
        if not places:
            return stopped(ORDINARY_P, "not-stated")
        if words := next((w for _, w, _ in (_label(o, paper) for o in row.statistic) if _SEVERAL_DF.search(w)), ""):
            return stopped(ORDINARY_P, "no-pattern", repr(words))
        # Without a statistic, p rests on B / SE alone.
        if words := next((w for o in (*row.coefficient, *row.se) if (w := _at(o, paper, _NOT_B_OVER_SE))), ""):
            return stopped(ORDINARY_P, "p-changed", repr(words))
    # "Exact p values" stop a Z, but not a t (ordinary_p.py).
    is_t = isinstance(name, Declared) and name.inputs["statistic_name"] == "t"
    anywhere = (_ANYWHERE, CHANGED_ANYWHERE, OTHER_P["t"], *(() if is_t else (OTHER_P["z"],)))
    words = next((w for o in row.p if (w := _at(o, paper, _AT_THE_P))), "") or next(
        (w for pattern in anywhere for w in said(paper, pattern)), "")
    if words:
        return stopped(ORDINARY_P, "p-changed", repr(words))
    return Declared(ORDINARY_P, {"ordinary_p": True}, {"ordinary_p": places})
