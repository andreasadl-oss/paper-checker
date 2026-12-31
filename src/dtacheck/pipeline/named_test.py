"""The rule `named-test`: which test the paper names behind the p (and χ²)
of a table of counts, for `chi-squared` (issue #84; ADR 0017, 0020).

It reads the words the extractor quoted as the test's name (`test`). A name
at the p itself (its cell, row label, column header, the table's caption, a
footnote it cites or none does, or its sentence) goes before one under a
methods or statistics title; one anywhere else is about other values.

- chi-squared, also with Fisher's test or beside tests for other data ("t
  test or chi-squared test"): `chi-squared`, which accepts Fisher's p too;
- Fisher's alone: `fisher`, but `chi-squared` if its sentence names that
  too, or it is quoted from the methods of a paper that does: which gave
  this p is not said;
- either beside a test the rule does not know ("Fisher's or Barnard's test"):
  nothing (`no-pattern`);
- any other test the rule knows (trend, McNemar, a model, Mann-Whitney):
  `other`; words it does not know: nothing (`no-pattern`).

A p that is not the plain test's own is declared nothing (`p-changed`):
corrected for several tests, weighted, clustered or simulated anywhere in
the paper, or "P values were adjusted"; adjusted, from a model or for trend at the p itself; and in a
table larger than 2x2, a test for trend anywhere (its χ² has other scores).

"No correction was made" stops nothing; "with and without correction", or none "for
secondary outcomes", does.

`named_at`, `said`, `changed_p` and `CHANGED_ANYWHERE` are shared with the rule
`ordinary-p` (ordinary_p.py, regression_rules.py), on the p beside a statistic; `cut` and
`named_at` with `group-test` (group_tests.py), on a t or F beside its groups.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from dtacheck.pipeline.rules import Declaration, Declared, NotDeclared, stopped
from dtacheck.pipeline.words import CORRECTIONS, Paper, Sentence, flat
from dtacheck.schema.provenance import Verified
from dtacheck.schema.record import HypothesisTest

__all__ = ["CHANGED_ANYWHERE", "CHI_SQUARED_NAME", "NAMED_TEST", "Named", "changed_p", "cut", "named_at", "named_test", "quoted_test", "said", "stated",
           "test_class"]

NAMED_TEST = "named-test"

CHI_SQUARED_NAME = re.compile(
    r"(?i)\bchi\b|\bchi[- ]?(?:squared?|2|\^2)|χ|(?<!\d )\bx(?:2|²)(?!\w)|\byates|"
    r"(?<!clopper[- ])(?<!clopper and )\bpearson\b(?!'?s? (?:r\b|correlation|coefficient|product))")
# The z test of two proportions is Pearson's test.
_Z_TEST = re.compile(r"(?i)\bz[- ]tests?\b")
_FISHER = re.compile(r"(?i)\bfisher|\bexact tests?\b")
_TREND = re.compile(r"(?i)\btrends?\b|\bcochran[- ]armitage|\blinear[- ]by[- ]linear|\bordinal\b")
# Tests of counts that are no plain chi-squared test, "chi-squared" in their name or not.
_SPECIAL = re.compile(
    _TREND.pattern + r"|\bmcnemar|\bmantel|\bCMH\b|\bstratified|\bwald\b|\brao[- ]scott|\bcochran'?s? q\b|\bweighted|"
    r"\b(?:logistic|linear|cox|poisson)\b|\bregression|\bmodels?\b|\bGEEs?\b|\bestimating equation|\bmonte carlo|\bsimulat\w+|"
    r"\bpermutation|\bbootstrap\w*|\bbayes\w*|\bobuchowski|\bbinomial tests?\b|\bgoodness")
# Tests of other data: beside a chi-squared test, they are for other rows.
_CONTINUOUS = re.compile(
    r"(?i)\bt[- ]?tests?\b|\bstudent|\bwelch|\bmann[- ]whitney|\bwilcoxon|\brank[- ]sum|\bkruskal|\bANOVAs?\b|\banalysis of variance|"
    r"\bU[- ]tests?\b|\bz[- ]tests?\b|\bmedian test|\blog[- ]?rank|\bdelong|\bspearman|\bpearson'?s? (?:r\b|correlation)|\bkolmogorov|"
    r"\bfriedman|\blikelihood[- ]ratio test")
_CUT = re.compile(r"(?i)[,;/]\s?|\s(?:or|and|and/or)\s")
_PLAIN = re.compile(r"(?i)\b(?:(?:two|one)-(?:sided|tailed)|tests?|p|values?|were|was|compared|using|with|by|the|a|an|of|for|statistical|"
                    r"significance|groups?|between|and|in|as|appropriate)\b")
# A part of a quote that names a test, known or not ("Barnard's").
_A_TEST = re.compile(r"(?i)\btests?\b|\bmethods?\b|\w's?(?!\w)")

# At the p itself: it is adjusted, corrected or a model's.
_AT_THE_P = re.compile(
    _TREND.pattern + r"|\b(?<!not )(?<!un)adjusted\b|(?<!yates )(?<!yates' )(?<!yates's )(?<!continuity[- ])\bcorrected\b|"
    r"(?<![Tt][12][- ])\bweighted\b|\bmcnemar|\bmantel|\bstratified|\bregression|\bmultivaria\w+|\bmodels?\b|\bGEEs?\b|"
    + CORRECTIONS + r"|\bmonte carlo|\bsimulated|\bpermutation|\bbootstrap\w*|\binteraction\b")
# Anywhere: every p may be changed.
_TESTS = r"(?:comparisons?|testing|tests|hypothes[ie]s|endpoints?|outcomes|contrasts|analyses)\b"
_KIND = r"(?:(?:pair-?wise|statistical|significance|hypothesis|group|simultaneous|planned|repeated|multiple|two|three|four|five|six|\d+) )"
_CORRECTED = r"\b(?:correct|adjust|account|control|allow|compensat)\w*"
CHANGED_ANYWHERE = re.compile(
    r"(?i)" + CORRECTIONS + r"|"
    # "A correction for the number of tests", "account for the three comparisons".
    + _CORRECTED + rf" (?:(?:was|were|made|applied|used) )*for (?:the )?(?:number of |{_KIND}){{1,3}}(?:\w+ )?{_TESTS}|"
    r"\b(?:control|inflat)\w* (?:for |of |the |an |overall )*(?:type[- ](?:I|1|one)|alpha)[- ]error|\btype[- ](?:I|1|one)[- ]error (?:rate )?(?:inflation|(?:was |is )?controlled)|\balpha[- ](?:error (?:was |is )?controlled|inflation)|"
    # A p from resampling; not a CI.
    r"\bbootstrap\w* (?:[\w-]+ ){0,2}(?:p\b|tests?\b)|\bp[- ]?values? (?:[\w,-]+ ){0,6}(?:bootstrap|permut|resampl|simulat)|\brandomi[sz]ation tests?\b|"
    rf"\bp[- ]?values? (?:\w+ ){{0,3}}(?:account|allow|control)\w* for\b|"
    r"(?<!non-)\badjusted p\b|"
    r"\bp[- ]?values? (?:(?!(?:and|or|from|not|never)\b)[\w()-]+ ){0,3}(?:adjusted|corrected|multiplied)\b(?! for continuity)|"
    rf"\bmultiple {_KIND}?{_TESTS}|\bmultiplicity|\bmonte carlo\b(?! cross)|"
    r"\bpermutation (?:tests?|p\b)|\brao[- ]scott|\b(?:survey|sampling)[- ]weight|\bcomplex (?:survey|sampl)|"
    r"\binverse probability|\bGEEs?\b|\bestimating equation|\bcluster(?:ed)? (?:data|effect|sampl)|(?<!hierarchical )\bclustering (?:was|within|of)")
# Post hoc tests, for a table of counts; `ordinary-p` has its own list by statistic (they leave an F's p alone).
_POST_HOC = re.compile(r"(?i)\btukey|\bdunn(?:ett)?\b")
# A correction that was not made: "no correction for ...", "... was not applied".
_NEGATED = re.compile(r"(?i)\b(?:no|not|(?<!with and )(?<!with or )without|neither|never)\b(?! (?:all|only)\b)(?: (?!(?:so|but|and|therefore|thus|hence|as|because)\b)[\w'-]+){0,6} ?$")
_NOT_MADE = re.compile(r"(?i)^[^.;,]{0,40}?\b(?:was|were|is|are) (?:not|never) (?:\w+ )?"
                       r"(?:applied|made|performed|used|done|carried|considered|corrected|adjusted|necessary|needed|required)\b")
# Not made for some values, so made for others.
_PARTLY = re.compile(r"(?i)\b(?:for|to|in|on) (?:the |any )?(?:secondary|explorat\w+|sub-?groups?|some|other|remaining)\b|\b(?:except|unless)\b")
# A sentence on accuracy or agreement says nothing about the p of a table of counts.
_ACCURACY = re.compile(r"(?i)\bsensitivit|\bspecificit|\bAUCs?\b|\barea under|\baccurac|\bagreement|\bkappa")
_P = re.compile(r"(?i)\bp[- ]?values?\b|\bp\b")


def cut(text: str) -> list[str]:
    """The tests a quote names ("t test or chi-squared test"), one by one."""
    return _CUT.split(text)


def test_class(words: str) -> set[str]:
    """What the words name: "chi-squared", "fisher", "special" (a test of
    counts that is neither), "continuous"; empty if nothing the rule knows."""
    text = flat(words)
    found = set()
    for part in cut(text):
        for name, pattern in (("special", _SPECIAL), ("chi-squared", CHI_SQUARED_NAME), ("fisher", _FISHER), ("continuous", _CONTINUOUS)):
            if pattern.search(part):
                found.add(name)
                if name == "special":
                    break
    return found


test_class.__test__ = False  # type: ignore[attr-defined]


def _quotes(h: HypothesisTest[Verified]) -> list[tuple[Verified, set[str]]]:
    """Each quote that names something, and what."""
    found = [(q, test_class(q.found)) for q in h.test]
    return [(q, c) for q, c in found if c or re.search(r"[^\W\d]", _PLAIN.sub("", flat(q.found)))]


def _unknown_part(words: str) -> bool:
    """Whether one of several tests named is none the rule knows: the p may
    be that one's."""
    return any(_A_TEST.search(part) and not test_class(part) and re.search(r"[^\W\d]", _PLAIN.sub("", re.sub(r"'s?(?!\w)", "", part)))
               for part in _CUT.split(flat(words)))


def quoted_test(h: HypothesisTest[Verified]) -> str | None:
    """The test quoted for a p, by the check's names (chi-squared beside
    others first); "not-recognised" for words the rule does not know."""
    quoted = _quotes(h)
    classes = set().union(*(c for _, c in quoted))
    if known := [name for name in ("chi-squared", "fisher") if name in classes]:
        return known[0]
    return "other" if classes else "not-recognised" if quoted else None


@dataclass(frozen=True)
class Named:
    """The quotes that name the test of a p, each with what it names: those at
    the p itself (`own`), and those that count (`used`: these, or if there are
    none, those about the whole paper)."""

    own: list[tuple[Verified, set[str]]]
    used: list[tuple[Verified, set[str]]]


def named_at(h: HypothesisTest[Verified], paper: Paper, printed: list[Verified], rule: str) -> Named | NotDeclared:
    """The quotes that name the test of the values `printed`."""
    quotes = _quotes(h)
    if not quotes:
        return stopped(rule, "not-stated")
    own = [(q, c) for q, c in quotes if any(paper.about(paper.at(q), o) for o in printed)]
    used = own or [(q, c) for q, c in quotes if paper.paper_wide(paper.at(q))]
    return Named(own, used) if used else stopped(rule, "stated-elsewhere", repr(quotes[0][0].found))


def named_test(h: HypothesisTest[Verified], paper: Paper) -> Declaration | None:
    """`test`, for a table of counts with a p or a χ²."""
    printed = [*h.p, *h.chi2]
    if not printed:
        return None
    named = named_at(h, paper, printed, NAMED_TEST)
    if isinstance(named, NotDeclared):
        return named
    own, used = named.own, named.used
    if odd := [q for q, c in used if not c or c & {"chi-squared", "fisher"} and _unknown_part(q.found)]:
        return stopped(NAMED_TEST, "no-pattern", repr(odd[0].found))
    classes = set().union(*(c for _, c in used))
    if "special" in classes and classes & {"chi-squared", "fisher"}:
        return stopped(NAMED_TEST, "methods-differ", ", ".join(repr(q.found) for q, _ in used))
    places = {"test": tuple(q.source for q, _ in used)}
    if not classes & {"chi-squared", "fisher"}:
        return Declared(NAMED_TEST, {"test": "other"}, places)

    if words := changed_p(h, paper, printed):
        return stopped(NAMED_TEST, "p-changed", repr(words))
    # Where both are named, which one gave this p is not said.
    if ("chi-squared" in classes or any(_Z_TEST.search(flat(q.found)) for q, _ in used)
            or (any(CHI_SQUARED_NAME.search(paper.at(q).text) for q, _ in own) if own else any(True for _ in paper.find(CHI_SQUARED_NAME)))):
        return Declared(NAMED_TEST, {"test": "chi-squared"}, places)
    return Declared(NAMED_TEST, {"test": "fisher"}, places)


def stated(paper: Paper, pattern: re.Pattern[str]) -> Iterator[tuple[Sentence, re.Match[str]]]:
    """Every match of a pattern that its sentence does not deny ("no
    correction for ...", "... was not applied")."""
    for s, m in paper.find(pattern):
        denied = _NEGATED.search(s.text[:m.start()]) or _NOT_MADE.search(s.text[m.end():])
        if not denied or _PARTLY.search(s.text):
            yield s, m


def said(paper: Paper, pattern: re.Pattern[str]) -> Iterator[str]:
    """The sentences of `stated`."""
    return (s.text for s, _ in stated(paper, pattern))


def changed_p(h: HypothesisTest[Verified], paper: Paper, printed: list[Verified], own_name: re.Pattern[str] | None = None) -> str:
    """The words saying that the p may be no plain test's own. `own_name`:
    the names of the test, if not one of a table of counts; then what is said
    of accuracy counts too, since the test may be of that."""
    for o in printed:
        rings = paper.around(o)
        if o.source.kind != "cell":
            rings = rings[:1]  # its sentence, not the whole paragraph
        for k, ring in enumerate(rings):
            for n in ring:
                if m := _AT_THE_P.search(n.text):
                    return n.text
                # A cited footnote names the test of this p alone.
                if n.source.kind == "footnote" and o.around and n.source.footnote in o.around.footnotes and (c := test_class(n.text)) and (
                        not own_name.search(n.text) if own_name else "continuous" in c and not c & {"chi-squared", "fisher"}):
                    return n.text
    larger = len(h.counts) > 2 or any(len(row) > 2 for row in h.counts)
    for s in paper.sentences:
        if larger and _TREND.search(s.text) and re.search(r"(?i)\btests?\b|\bp\b|armitage|linear-by", s.text):
            return s.text
    patterns = (CHANGED_ANYWHERE,) if own_name else (CHANGED_ANYWHERE, _POST_HOC)
    return next((text for pattern in patterns for text in said(paper, pattern)
                 if own_name or _P.search(text) or not _ACCURACY.search(text)), "")
