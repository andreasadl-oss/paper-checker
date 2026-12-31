"""The rule `ordinary-p`: whether the p printed beside a statistic is its
ordinary p, for `statistic-to-p`, `z-or-q` and `f-to-p` (issue #78; ADR 0021).

Declared if the paper names a test that has the printed statistic, in the
words the extractor quoted as the test's name (places as in named_test.py),
and nothing suggests another p. The names, by statistic: t test; ANOVA, F
test; chi-squared test; Pearson's correlation; DeLong, z test, Wald, a rank
test; Cochran's Q.

What suggests another p (`p-changed`): what stops `named-test`; a p said to be
adjusted or corrected; and, anywhere in the paper, by statistic:

- t, F: Welch's test (its df may be printed rounded);
- F: Greenhouse-Geisser, Huynh-Feldt, repeated measures;
- chi-squared: Fisher's test, an exact p, a continuity correction;
- r: Spearman's or Kendall's correlation, Fisher's z;
- Z, Q: an exact p; Z: a continuity correction;
- t, chi-squared, Z: a post hoc test (Tukey, Dunn, ...).

The Z of a rank test, and Cochran's Q for related proportions, are often printed
with an exact p. So they also need a word such as "asymptotic" near the value or in
the methods (else `may-be-exact`). The heterogeneity Q of a meta-analysis does not.

On a regression row the rule is in regression_rules.py.
"""

from __future__ import annotations

import re

from dtacheck.pipeline.named_test import CHI_SQUARED_NAME, changed_p, named_at, said
from dtacheck.pipeline.rules import Declaration, Declared, NotDeclared, stopped
from dtacheck.pipeline.words import Paper, flat
from dtacheck.schema.provenance import Verified
from dtacheck.schema.record import HypothesisTest

__all__ = ["ORDINARY_P", "OTHER_P", "ordinary_p"]

ORDINARY_P = "ordinary-p"

_RANK = r"\bmann[- ]whitney|\bwilcoxon|\brank[- ]sum|\bsigned[- ]rank|\bU[- ]tests?\b"
_NAME = {
    "t": re.compile(r"(?i)\bt[- ]?tests?\b|\bstudent"),
    "f": re.compile(r"(?i)\bAN(?:C)?OVAs?\b|\banalys[ie]s of (?:co)?variance|\bF[- ]tests?\b"),
    "chi2": CHI_SQUARED_NAME,
    "r": re.compile(r"(?i)\bpearson(?:'?s)? (?:product[- ]moment |linear )?(?:correlation|coefficient|r\b)|\bproduct[- ]moment"),
    "z": re.compile(r"(?i)\bdelong|\bz[- ]tests?\b|\bwald\b|" + _RANK),
    "q": re.compile(r"(?i)\bcochran'?s? q\b|\bQ[- ](?:tests?|statistics?)\b|\bheterogeneity"),
}
# A named test of another kind, "t test" or "chi-squared" in its name or not.
_VARIANT = re.compile(
    r"(?i)\bbootstrap|\bpermutation|\brandomi[sz]ation|\bmonte carlo|\bsimulat|\bbayes|\bweighted|\brobust|\btrimmed|\byuen|"
    r"\bmodels?\b|\bregression|\bGEEs?\b|\bstratified|\bmantel|\bmcnemar|\btrends?\b|\barmitage|\blinear[- ]by|\bcluster")

_ADJUSTED_P = r"\b(?:adjusted|corrected) p\b|\bp[- ]?values? (?:(?:were|was|are) )?(?:then |also |all )?(?:adjusted|corrected)\b"
_WELCH = r"|\bwelch|\bsatterthwaite|\bunequal varianc|\bbrown[- ]forsythe"
_POST_HOC = r"|\btukey|\bscheff|\bdunn|\bgames[- ]howell|\bnewman[- ]keuls|\bduncan'?s|\bpost[- ]?hoc"
_EXACT = r"|(?<!fisher )(?<!fisher's )\bexact (?:tests?\b|p\b|p-|significance|probabilit|wilcoxon|mann|version|permutation)"
_CONTINUITY = r"|\bcontinuity|\byates"
OTHER_P = {name: re.compile("(?i)" + _ADJUSTED_P + more) for name, more in {
    "t": _WELCH + _POST_HOC,
    "f": _WELCH + r"|\bgreenhouse|\bgeisser|\bhuynh|\bfeldt|\bsphericity|\bmauchly|\brepeated[- ]measure|"
                  r"\bwithin[- ](?:subject|participant|patient)|\bmixed\b|\bsplit[- ]plot",
    "chi2": _EXACT + _CONTINUITY + _POST_HOC + r"|\bfisher",
    "r": r"|\bspearman|\bkendall|\brank correlation|\bfisher'?s? (?:r[- ]to[- ])?z\b",
    "z": _EXACT + _CONTINUITY + _POST_HOC,
    "q": _EXACT,
}.items()}
_ASYMPTOTIC = re.compile(r"(?i)\basymptotic|\bnormal approximation|\bz[- ]approximation|\blarge[- ]sample|\bchi[- ]squared? approximation")
_META_ANALYSIS = re.compile(r"(?i)\bmeta-?\s?analy")


def ordinary_p(h: HypothesisTest[Verified], statistic: str, paper: Paper) -> Declaration | None:
    """`ordinary_p`, for the p beside one of the test's statistics ("t", "f",
    "chi2", "r", "z" or "q")."""
    if not h.p:
        return None
    named = named_at(h, paper, h.p, ORDINARY_P)
    if isinstance(named, NotDeclared):
        return named
    quotes = [q for q, _ in named.used if _NAME[statistic].search(flat(q.found))]
    if not quotes:
        return stopped(ORDINARY_P, "no-pattern", ", ".join(repr(q.found) for q, _ in named.used))
    if variant := next((q.found for q in quotes if _VARIANT.search(flat(q.found))), ""):
        return stopped(ORDINARY_P, "p-changed", repr(variant))
    if statistic in ("f", "chi2") and h.paired:
        return stopped(ORDINARY_P, "p-changed", repr(h.paired[0].found))
    words = changed_p(h, paper, h.p, own_name=_NAME[statistic]) or next(said(paper, OTHER_P[statistic]), "")
    if words:
        return stopped(ORDINARY_P, "p-changed", repr(words))
    if _exact_is_common(statistic, quotes, paper) and not any(
            any(paper.about(s, o) for o in h.p) or paper.paper_wide(s) for s, _ in paper.find(_ASYMPTOTIC)):
        return stopped(ORDINARY_P, "may-be-exact", repr(quotes[0].found))
    return Declared(ORDINARY_P, {"ordinary_p": True}, {"ordinary_p": tuple(q.source for q in quotes)})


def _exact_is_common(statistic: str, quotes: list[Verified], paper: Paper) -> bool:
    if statistic == "z":
        return any(re.search("(?i)" + _RANK, flat(q.found)) for q in quotes)
    if statistic == "q":
        return not (all("heterogeneity" in paper.at(q).text.lower() for q in quotes) and any(True for _ in paper.find(_META_ANALYSIS)))
    return False
