"""The rules on a t or F printed beside its groups' means and SDs, for
`independent-t`, `paired-t` and `one-way-anova` (issue #79; ADR 0022).

**`group-test`** (`test`): the test the paper names, from the words the
extractor quoted as its name (places as in named_test.py):

- a t test: `student`; Welch's, or one for unequal variances: `welch`; of a
  paired t: `paired-t`; an ANOVA: `anova`, `welch` or `brown-forsythe`;
- a test or model with another t or F (ANCOVA, a two-way or mixed model,
  repeated measures, a post hoc test, a bootstrap, ...): `other`;
- both kinds: nothing (`methods-differ`), as which one gave this value is not
  said; words it does not know, a Mann-Whitney test too: nothing (`no-pattern`).

Beside another named test, `welch` and `brown-forsythe` win: they let a df
printed as a whole number count as theirs. So they are not declared if the paper
speaks of an ANCOVA or of adjusting for something, whose df may be the same.

**`log-transformed`**: such a t or F may be of log values, and its df does not
show it. So the three checks do not run if the paper says anywhere that
values were log-transformed, or gives geometric means. Words that only sound
like it ("log-rank", "logistic", "log-likelihood", "log odds") do not count, nor
does "not log-transformed"; "with and without log transformation" does.
"""

from __future__ import annotations

import re
from typing import Literal

from dtacheck.pipeline.named_test import cut, named_at, stated
from dtacheck.pipeline.rules import Declaration, Declared, NotDeclared, stopped
from dtacheck.pipeline.words import ANOVA_NAME, POST_HOC, RESAMPLED, T_NAME, UNEQUAL_VARIANCES, Paper, flat
from dtacheck.schema.provenance import Verified
from dtacheck.schema.record import HypothesisTest

__all__ = ["GROUP_TEST", "LOG_TRANSFORMED", "group_test", "log_transformed"]

GROUP_TEST = "group-test"
LOG_TRANSFORMED = "log-transformed"

_OTHER = (
    r"(?i)\bM?ANCOVAs?\b|\bMANOVAs?\b|\bcovarian|\bcovariate|\badjust|\bregression|\bmodels?\b|\bGEEs?\b|\bestimating equation|"
    r"\bmixed\b|\b(?:two|three|2|3|multi)-?\s?way\b|\bfactorial|\bmultivaria|\bcluster|"
    + RESAMPLED + "|" + POST_HOC + r"|\bpairwise|\bnon-?\s?inferiority|\bequivalence")
_OTHER_T = re.compile(_OTHER)
_OTHER_UNPAIRED = re.compile(_OTHER + r"|\b(?:RM|r)[- ]?ANOVA|\bpaired|\bmatched|\brepeated|\bwithin\b|\bone[- ]sample|\bdependent[- ]samples?")
_WELCH = re.compile("(?i)" + UNEQUAL_VARIANCES)
_BROWN_FORSYTHE = re.compile(r"(?i)\bbrown[- ]forsythe")
_OF_VARIANCES = re.compile(r"(?i)\b(?:homogeneity|equality|homoscedasticity)\b")  # what a Brown-Forsythe test may also be of
_T = re.compile("(?i)" + T_NAME)
_ANOVA = re.compile("(?i)" + ANOVA_NAME)
_ADJUSTING = re.compile(
    r"(?i)\bM?ANCOVAs?\b|\bcovaria(?:nce|tes?|bles?)\b|\blinear (?:\w+ )?(?:models?|regression)\b|\b(?:least[- ]squares?|marginal) means|"
    r"\b(?:adjust|correct)(?:ed|ing|ments?|ions?) (?:were |was |made )*(?:for|to)\b(?! (?:the )?(?:multipl|number of|repeated|continuity|sphericity))|"
    r"-adjusted\b|\badjusted (?:mean|difference|score|comparison|analys|effect|t\b|F\b)|"
    r"\b(?:controll(?:ed|ing)|to control|allow(?:ed|ing)?|tak(?:en|ing) account) for\b(?! (?:the )?(?:multipl|number of))|"
    r"\baccount(?:ed|ing)? for\b(?! (?:the )?(?:multipl|number of|\d|about|approximately|most|half|nearly|almost|majority))|\binto account\b")

_LOG = re.compile(
    r"(?i)\blogarithm|\blog[- ]?(?:10|2|e\b|\u2081\u2080|\u2082|\u2091)|\blog-?\s?normal|\blogtransform|(?-i:\bLN)[- ]?transform|"
    r"\b(?:converted|transformed|changed|expressed) (?:\w+ ){0,3}?logs\b|\b(?:took|take|taking|taken) (?:the )?logs?\b|\blogs (?:were|was) taken|"
    r"\blogs of (?:the )?(?:\w+ )?(?:(?-i:[A-Z]{2,})|values?|data|concentrations?|levels?|tit(?:re|er)s?|scores?|measurements?|times?)\b|"
    r"(?-i:(?<!\d )\bGMTs?\b)|\bback-?\s?transform|"
    r"\blogged\b(?! (?:in|on|out|into|onto|by)\b)|\b(?:natural|common)[- ]logs?\b|\bgeometric (?:means?|SDs?|standard dev)|"
    r"(?-i:\b[Ll]n)(?=[- ]?\(|[- ]\w)|(?-i:\b[Ll]og(?=[A-Z])(?!MAR|OR|HR|RR|DOR|R))|\banti-?log|"
    r"\blog\b(?![- ]{0,2}(?:rank|likelihood|odds|ORs?\b|HRs?\b|RRs?\b|DORs?\b|hazards?|risks?|relative|rates?|ratios?|diagnostic|"
    r"partial|binomial|linear|logistic|log\b|minus|link|MAR\b|books?\b|files?\b|sheets?\b|entr(?:y|ies)|in\b|on\b|out\b|off\b|"
    r"of (?:the |all |their |any )*(?:symptom|event|adverse|visit|activit|call|patient|excluded)|(?:was|were) (?:kept|filled|completed|maintained)))")


# Said not to be done: only right beside the word. In "data were not normally
# distributed and were log-transformed" the "not" is of something else.
_NOT_BEFORE = re.compile(r"(?i)\b(?:no|not|never|without)(?: (?:be|been|any|further|a|apply|use|need|for|to))*\s*$")
# Not all: "with and without log transformation", "data that were not log-transformed".
_NOT_ALL = re.compile(
    r"(?i)\b(?:(?:with )?(?:and|or)|(?:that|which|those|if|unless|whether|when|where)(?: \w+){0,2}?) (?:no|not|never|without)(?: (?:been|be|any|a))*\s*$")
_NOT_AFTER = re.compile(r"(?i)^(?:ic)?[- ]?transformations? (?:was|were) not\b")


def _named(words: str, statistic: str) -> set[str]:
    """What a quote names, part by part; empty if nothing the rule knows."""
    found = set()
    for part in cut(words):
        if (_OTHER_T if statistic == "paired" else _OTHER_UNPAIRED).search(part):
            found.add("other")
        elif statistic == "paired":
            found |= {"paired-t"} if _T.search(part) else set()
        elif _WELCH.search(part):
            found.add("welch")
        elif statistic == "f" and _BROWN_FORSYTHE.search(part):
            found.add("brown-forsythe")
        elif (_ANOVA if statistic == "f" else _T).search(part):
            found.add("anova" if statistic == "f" else "student")
    return found


def group_test(h: HypothesisTest[Verified], statistic: Literal["t", "paired", "f"], paper: Paper) -> Declaration:
    """`test`, for a t of two groups, a paired t or an F."""
    named = named_at(h, paper, [*h.p, *(h.f if statistic == "f" else h.t)], GROUP_TEST)
    if isinstance(named, NotDeclared):
        return named
    quotes = [q for q, _ in named.used]
    words = ", ".join(repr(q.found) for q in quotes)
    found: set[str] = set()
    for q in quotes:
        names = _named(flat(q.found), statistic)
        if "brown-forsythe" in names and _OF_VARIANCES.search(paper.at(q).text):
            names.discard("brown-forsythe")
        found |= names
    if not found:
        return stopped(GROUP_TEST, "no-pattern", words)
    if "other" in found and len(found) > 1:
        return stopped(GROUP_TEST, "methods-differ", words)
    test = next(t for t in ("other", "welch", "brown-forsythe", "anova", "student", "paired-t") if t in found)
    if test in ("welch", "brown-forsythe") and (text := next((s.text for s, _ in stated(paper, _ADJUSTING)), "")):
        return stopped(GROUP_TEST, "methods-differ", f"{words}, and {text!r}")
    return Declared(GROUP_TEST, {"test": test}, {"test": tuple(q.source for q in quotes)})


def log_transformed(paper: Paper) -> NotDeclared | None:
    """Why the three checks do not run on this paper, if it speaks of log values."""
    for sentence, m in paper.find(_LOG):
        text = sentence.text
        before = text[:m.start()]
        if (not _NOT_BEFORE.search(before) or _NOT_ALL.search(before)) and not _NOT_AFTER.search(text[m.end():]):
            return stopped(LOG_TRANSFORMED, "log-transformed", repr(text))
    return None
