"""The rule `ordinary-p`: whether the p printed beside a statistic is its
ordinary p, for `statistic-to-p`, `z-or-q` and `f-to-p` (issue #78; ADR 0021).

Declared if the paper names a test that has the printed statistic, in the
words the extractor quoted as the test's name (places as in named_test.py),
and nothing suggests another p. The names, by statistic: t test; ANOVA, F
test; chi-squared test; Pearson's correlation; DeLong, z test, Wald, a rank
test; Cochran's Q.

What suggests another p (`p-changed`): what stops `named-test`; a p said to be
adjusted or corrected; and, anywhere in the paper, by statistic:

- t, F: Welch's test, unequal or tested variances (Levene), corrected df: such a
  df may be printed rounded;
- F: Greenhouse-Geisser, Huynh-Feldt, repeated measures, a factor within persons,
  values over time;
- chi-squared: Fisher's or another exact test, an exact p, a continuity correction;
- r: Spearman's or Kendall's correlation, Fisher's z;
- Z, Q: an exact p; Z: a continuity correction;
- t, chi-squared, Z: a post hoc test (Tukey, Dunn, ...).

"Exact p values are given" often means only "not as p < .05". So it does not stop a
t, F or r, whose exact p is rare; beside a chi-squared, Z or Q it does. Exact
confidence intervals say nothing about p.

The Z of a rank test, and Cochran's Q for related proportions, are often printed
with an exact p. So they also need a word such as "asymptotic" near the value or in
the methods, without a condition ("if n > 20") (else `may-be-exact`). The heterogeneity Q of a meta-analysis does not.

On a regression row the rule is in regression_rules.py.
"""

from __future__ import annotations

import re

from dtacheck.pipeline.named_test import CHI_SQUARED_NAME, changed_p, named_at, said, stated
from dtacheck.pipeline.rules import Declaration, Declared, NotDeclared, stopped
from dtacheck.pipeline.words import ANOVA_NAME, POST_HOC, RESAMPLED, T_NAME, UNEQUAL_VARIANCES, Paper, flat
from dtacheck.schema.provenance import Verified
from dtacheck.schema.record import HypothesisTest

__all__ = ["ORDINARY_P", "OTHER_P", "ordinary_p"]

ORDINARY_P = "ordinary-p"

_RANK = r"\bmann[- ]whitney|\bwilcoxon|\brank[- ]sum|\bsigned[- ]rank|\bU[- ]tests?\b"
_NAME = {
    "t": re.compile("(?i)" + T_NAME),
    "f": re.compile("(?i)" + ANOVA_NAME + r"|\bANCOVAs?\b|\banalys[ie]s of covariance"),
    "chi2": CHI_SQUARED_NAME,
    "r": re.compile(r"(?i)\bpearson(?:'?s)? (?:product[- ]moment |linear )?(?:correlation|coefficient|r\b)|\bproduct[- ]moment"),
    "z": re.compile(r"(?i)\bdelong|\bz[- ]tests?\b|\bwald\b|" + _RANK),
    "q": re.compile(r"(?i)\bcochran'?s? q\b|\bQ[- ](?:tests?|statistics?)\b|\bheterogeneity"),
}
# A named test of another kind, "t test" or "chi-squared" in its name or not.
_VARIANT = re.compile(
    "(?i)" + RESAMPLED + r"|\bmonte carlo|\bsimulat|"
    r"\bmodels?\b|\bregression|\bGEEs?\b|\bstratified|\bmantel|\bmcnemar|\btrends?\b|\barmitage|\blinear[- ]by|\bcluster")

_ADJUSTED_P = r"\b(?:adjusted|corrected) p\b|\bp[- ]?\(?adj|\bp[- ]?values? (?:(?:were|was|are) )?(?:then |also |all )?(?:adjusted|corrected)\b"
_DF = r"(?:degrees? of freedom|d\.?f\b\.?)"
_WELCH = (
    "|" + UNEQUAL_VARIANCES + r"|\bbrown[- ]forsythe|\blevene|\bbartlett|\b(?:equality|homogeneity) of (?:the )?(?:\w+ )?varianc|\bkenward|\bcochran[- ]cox|"
    rf"\b{_DF} (?:[\w-]+ ){{0,4}}(?:correct|adjust|modif|round|reduc|approximat)|"
    rf"\b(?:correct|adjust|modif|fraction|round|reduc|approximat|non-?integer)\w* (?:(?:the|for|of|in) )*{_DF}")
_POST_HOC = "|" + POST_HOC
_NOT_FISHER = r"(?<!fisher )(?<!fisher's )(?<!fishers )(?<!fisher-)"
_NO_INTERVAL = r"\A(?!.*(?:\bconfidence\b|\bCIs?\b)).*"  # in a sentence on none
_EXACT = (
    r"|" + _NOT_FISHER + r"\bexact,? (?:\(?(?:one|two|1|2)[- ](?:sided|tailed)\)?,? |mc-?nemar |asymptotic |and |or )*"
    r"(?:tests?\b|p\b|p-|significance|probabilit|wilcoxon|mann|version|permutation|chi|χ|logistic|conditional)|"
    r"\bp[- ]?values? (?:\w+ ){0,6}?exact(?:ly)?\b|"
    + _NO_INTERVAL + _NOT_FISHER + r"\bexact (?:\w+ )?(?:methods?|distributions?|inference|statistics|procedures?|approach|calculation)")
_CONTINUITY = r"|\bcontinuity|\byates|\bsmall[- ]sample (?:correct|adjust)"
OTHER_P = {name: re.compile("(?i)" + _ADJUSTED_P + more) for name, more in {
    "t": _WELCH + _POST_HOC,
    "f": _WELCH + r"|\bgreenhouse|\bgeisser|\bhuynh|\bfeldt|\bsphericity|\bmauchly|\bepsilon[- ](?:correct|adjust)|"
                  r"\brepeated[- ](?:measure|observation|assessment|occasion|ANOVA)|\b(?:RM|r)[- ]?ANOVA|\bANOVA[- ]RM\b|\bmixed\b|\bsplit[- ]plot|"
                  r"\bwithin(?:-?(?:,| and| or) |[- ](?:\w+-)?)(?:between|factor|subject|participant|patient|person|individual|group|reader|rater|observer|"
                  r"animal|child|case|pair|condition|design|effect)|\bintra-?(?:subject|participant|patient|person|individual)|\bblocking\b|\brandomi[sz]ed block|"
                  r"\bpaired (?:measure|data|values?|samples?|observations?)\w*[^.;]{0,40}\bANOVA|\brandom (?:factor|effect)|\bover time\b|\btime[- ]?points?\b|"
                  r"\b(?:baseline|visits?|days?|weeks?|months?)\b[^.;]{0,60}\b(?:ANOVA|analysis of variance)",
    "chi2": _EXACT + _CONTINUITY + _POST_HOC + r"|\bfisher|\bfreeman[- ]halton|\bbarnard|\bboschloo|\bmid-?p\b|"
            r"(?<!un-)\bcorrected (?:\w+ )?(?:chi|χ|x ?[2²])|(?:\bchi[- ]?squared?|χ ?[2²])(?: \w+){0,3} corrected\b",
    "r": r"|\bspearman|\bkendall|\b(?:rank|nonparametric|non-parametric) correlation|\bfisher'?s? (?:r[- ]to[- ])?(?:z\b|transform)",
    "z": _EXACT + _CONTINUITY + _POST_HOC,
    "q": _EXACT,
}.items()}
_ASYMPTOTIC = re.compile(
    r"(?i)\basymptotic(?:ally)?\b(?! (?:\d+ ?% )?(?:confidence|CIs?\b|intervals?|standard|varianc|normality))|\b(?:normal|z|chi[- ]squared?)[- ]approximation|"
    r"\blarge[- ]sample (?:approximation|p\b|p-|tests?\b|z\b|method|theory|version|significance)")
# Then below some n the p is another.
_CONDITION = re.compile(r"(?i)\b(?:if|when|where|unless|otherwise|only|except|depending|instead|rather than|appropriate|for (?:large|small|n\b|samples|groups))\b|\bn ?[<>≥≤]")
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
            any(paper.about(s, o) for o in h.p) or paper.paper_wide(s) for s, _ in stated(paper, _ASYMPTOTIC)
            if not _CONDITION.search(s.text)):
        return stopped(ORDINARY_P, "may-be-exact", repr(quotes[0].found))
    return Declared(ORDINARY_P, {"ordinary_p": True}, {"ordinary_p": tuple(q.source for q in quotes)})


def _exact_is_common(statistic: str, quotes: list[Verified], paper: Paper) -> bool:
    if statistic == "z":
        return any(re.search("(?i)" + _RANK, flat(q.found)) for q in quotes)
    if statistic == "q":
        return not (all("heterogeneity" in paper.at(q).text.lower() for q in quotes) and any(True for _ in paper.find(_META_ANALYSIS)))
    return False
