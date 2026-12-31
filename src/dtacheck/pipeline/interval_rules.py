"""The rules that declare what `sens-spec-ci` needs to test an interval
(issue #75; ADR 0016, 0020): the method the paper names, that the level is
95%, and that each patient gives one result.

**`ci-method`**. A sentence that speaks of an interval, or whose words the
extractor quoted, names a method if one of `_NAMES` is in it. It is cut
into parts ("Wilson for sensitivity, bootstrap for the AUC"), and a part
that is only about another quantity is left out. What it covers:

- a table's caption, footnote, header or row label: the values it stands
  over; a paragraph: the values printed in it;
- a paragraph under a methods or statistics title: every interval in the
  paper that no nearer place names a method for.

Two methods for one interval declare nothing (`methods-differ`), also if the
second stands in the next sentence, which need not say "interval"; nor do
quoted words the rule does not recognise (`no-pattern`). A method that is
recognised but not computed (bootstrap, GEE, Bayesian, ...) is `other`.

**`ci-level`**. 95%, unless something says otherwise (decided by the user,
2026-12-28). The nearest level printed at the value decides; if there is
none, another level anywhere in the paper stops the rule.

**`one-per-patient`**. One result per patient, unless something says
otherwise (the same). The nearest "per patient" or "per lesion" decides; if
there is none, any lesion-level or clustered analysis in the paper stops
the rule. Group sizes that count lesions, eyes or samples always do.
"""

from __future__ import annotations

import re

from dtacheck.pipeline.rules import Declaration, Declared, NotDeclared, stopped
from dtacheck.pipeline.words import SENTENCE_END, UNIT, UNIT_PLURAL_ONLY, Paper, Sentence, flat, quotes
from dtacheck.schema.provenance import Verified
from dtacheck.schema.record import Comparison, Pointer

__all__ = ["CI_LEVEL", "CI_METHOD", "ONE_PER_PATIENT", "ci_level", "ci_method", "covered", "named_methods", "one_per_patient",
           "quoted_methods"]

CI_METHOD = "ci-method"
CI_LEVEL = "ci-level"
ONE_PER_PATIENT = "one-per-patient"

METRICS = ("sensitivity", "specificity")


# --- The method ------------------------------------------------------------------------------

_INTERVAL = re.compile(r"(?i:\bconfidence\b|\bcredib\w+|\bintervals?\b)|\bC\.?I\.?s?\b|\bCrIs?\b")
# What a name in the paper is: an input of the check. A name earlier in the
# list wins over a vaguer one in the same part ("exact Clopper-Pearson").
_NAMES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("other", re.compile(
        r"(?i)\bboot-?strap\w*|\bbayes\w*|\bcredib\w+|\bGEEs?\b|\bgenerali[sz]ed estimating|\bcluster\w*|\brobust\b|"
        r"\bsandwich\b|\bbivariate\b|\b(?:random|mixed)[- ](?:effects?|models?)|\bhierarchical\b|\bjack-?kni\w+|\bnewcombe\w*|"
        r"\barc-?sine?\w*|\bfreeman\b|\bpoisson\b|\bdelta method|\bpermutation|\brao[- ]scott|\bobuchowski|\bblyth\b|"
        r"\bexact logistic|\bgeneralized linear|\blogistic regression|\bfieller|\bmcnemar")),
    ("clopper-pearson", re.compile(r"(?i)\bclopper\b(?:\s*(?:-|and|&)?\s*pearson)?")),
    ("agresti-coull", re.compile(r"(?i)\bagresti\b(?:\s*(?:-|and|&)?\s*coull)?|\b(?:adjusted|modified)[- ]wald|\bplus[- ]four\b")),
    ("mid-p", re.compile(r"(?i)\bmid-?\s?p\b")),
    ("jeffreys", re.compile(r"(?i)\bjeffreys?\b")),
    ("wilson", re.compile(r"(?i)\bwilson(?!'?s? disease)\b|\bscore(?:-based)? (?:method|interval|confidence|limits|CI)")),
    ("likelihood-ratio", re.compile(r"(?i)\bprofile[- ]likelihood|\blikelihood(?:[- ]ratio)?[- ]based")),
    ("logit", re.compile(r"(?i)\blogit\b")),
    ("wald", re.compile(r"(?i)\bwald\b(?! (?:tests?|chi|stat))|\bnormal[- ](?:theory )?approximation|\basymptotic\b")),
    ("exact", re.compile(r"(?i)\bexact\b(?! (?:tests?|p\b))|\bblaker")),
)
_SPECIFIC = ("clopper-pearson", "mid-p", "jeffreys", "wilson", "agresti-coull")  # any of them may be called exact, binomial, ...

# "Fisher's exact", "instead of Wald": no name of the method used.
_NOT_USED = re.compile(r"(?i)\bfisher(?:'?s)?(?:[- ]\w+)?[- ]exact(?: tests?)?|\b(?:instead of|rather than|unlike|not the)\b[^,;:]*")
_CUT = re.compile(r"(?i)[;,:]\s|\s(?:and|while|whereas|but)\s")

_SENS = re.compile(r"(?i)\bsensitivit|\btrue[- ]positive rate|\bTPR\b|\brecall\b")
_SPEC = re.compile(r"(?i)\bspecificit|\btrue[- ]negative rate|\bTNR\b")
_BOTH = re.compile(r"(?i)\bdiagnostic (?:accuracy|performance|measures?|indices|estimates?|parameters?|values?)|\bproportions?\b|"
                   r"\btest (?:performance|accuracy|characteristics)|\baccuracy (?:measures?|estimates?|parameters?)")
_ELSE = re.compile(
    r"(?i)\b(?:AUC|AUROC|ROC)s?\b|\barea under|\bkappa|\bodds|\b(?-i:[adDA]?ORs?)\b|\blikelihood ratios?\b(?![- ]based)|\bLRs?\b|"
    r"\bhazard|\brelative risk|\b(?:risk|rate) ratio|\bdifferences?\b|\bpredictive value|\b[PN]PVs?\b|\bmeans?\b(?! of)|"
    r"\bmedians?\b|\bcorrelation|\bcoefficient|\bICC\b|\bregression\b|\bprevalence|\byouden|\bincidence|\bdelong|\bhanley|"
    r"\baccuracy\b|\bbias\b|\blimits of agreement|\bsurvival")
_BETWEEN = re.compile(r"(?i)\b(?:differences?|comparisons?|changes?) (?:\w+ )?(?:in|of|between)\b|\bcompar(?:e|ed|ing)\b")


def covered(part: str) -> tuple[str, ...]:
    """The metrics a part of a sentence is about: both if it names no
    quantity, none if only others."""
    if _BETWEEN.search(part):
        return ()
    named = tuple(m for m, p in zip(METRICS, (_SENS, _SPEC)) if p.search(part))
    if named or not _ELSE.search(part) or _BOTH.search(part):
        return named or METRICS
    return ()


def _parts(text: str) -> list[tuple[int, int]]:
    """A sentence cut into parts that each name a method, as (start, end). A
    piece without one goes with the next, or, where the quantity comes after
    the method ("Wilson for sensitivity and specificity"), with the last."""
    cuts = [m.end() for m in _CUT.finditer(text)]
    pieces = list(zip([0, *cuts], [*cuts, len(text)]))
    named = [any(p.search(text, a, b) for _, p in _NAMES) for a, b in pieces]
    if sum(named) < 2:
        return [(0, len(text))]
    first_a, first_b = pieces[named.index(True)]
    at = min(m.start() for _, p in _NAMES if (m := p.search(text, first_a, first_b)))
    quantity = [m.start() for p in (_SENS, _SPEC, _BOTH, _ELSE) if (m := p.search(text, 0, first_b))]
    after = bool(quantity) and min(quantity) > at
    out: list[tuple[int, int]] = []
    start = 0
    for k, (a, b) in enumerate(pieces):
        if named[k]:
            if after and out:
                out[-1] = (out[-1][0], a)
                start = a
            out.append((start, b))
            start = b
    out[-1] = (out[-1][0], len(text))
    return out


Named = tuple[Sentence, int, int, str, tuple[str, ...]]  # (sentence, start, end, method, metrics)


def _named(s: Sentence) -> list[Named]:
    """Each method a sentence names, with the metrics it is named for."""
    text = _NOT_USED.sub(lambda m: " " * len(m[0]), s.text)
    out: list[Named] = []
    respectively = re.search(r"(?i)\brespectively\b", text)
    for a, b in [(0, len(text))] if respectively else _parts(text):
        found = [(name, m) for name, p in _NAMES for m in p.finditer(text, a, b)]
        names = {name for name, _ in found}
        if names & {*_SPECIFIC, "other"}:
            names -= {"exact"}
        if len(names) > 1 and "wald" in names and re.search(r"(?i)\b(?:adjusted|modified)[- ]wald", text[a:b]):
            names -= {"wald"}
        metrics = covered(text[a:b])
        out += [(s, m.start(), m.end(), name, metrics) for name, m in found if name in names]
    return out


def named_methods(c: Comparison[Verified], paper: Paper) -> list[Named]:
    """Every method named in the paper, in a sentence that speaks of an
    interval or in words quoted for this comparison."""
    return [n for s in paper.sentences for n in _named(s)
            if _INTERVAL.search(s.text) or any(quotes(q, s, n[1], n[2]) for q in c.ci_method)]


# Words of a quote that name no method: it says only that there is a CI.
_PLAIN = re.compile(
    r"(?i)\b(?:\d+(?:\.\d+)?|confidence|intervals?|limits?|CIs?|two|sided|were|was|are|is|be|computed|calculated|estimated|"
    r"determined|constructed|derived|obtained|reported|given|presented|shown|provided|expressed|the|a|an|with|their|its|for|of|"
    r"and|in|at|by|all|each|associated|corresponding|using|as|sensitivity|specificity|sensitivities|specificities|values?|"
    r"data|percent|level|parentheses|brackets|we)\b")


def _names_none(q: Verified, paper: Paper) -> bool:
    """Whether a quote says only that there is an interval, or is about
    another quantity's ("DeLong's method")."""
    return (not re.search(r"[^\W\d]", _PLAIN.sub("", flat(q.found)))
            or not covered(flat(q.found)) or not covered(paper.at(q).text))


def quoted_methods(c: Comparison[Verified], paper: Paper) -> set[str]:
    """The methods quoted for the comparison's intervals, by the check's names;
    "not-recognised" if words are quoted that the rule does not know."""
    named = named_methods(c, paper)
    touched = [(q, [n for n in named if quotes(q, *n[:3])]) for q in c.ci_method if not _names_none(q, paper)]
    methods = {n[3] for _, found in touched for n in found if n[4]}
    return methods or {"not-recognised" for _, found in touched if not found}


def _limits(c: Comparison[Verified], metric: str) -> list[Verified]:
    return [*getattr(c, f"{metric}_ci_lower"), *getattr(c, f"{metric}_ci_upper")]


def _in_the_next_sentence(paper: Paper) -> list[Named]:
    """Methods named right after a sentence on intervals, in one that does
    not say "interval" itself ("For estimates above 90%, the exact method was
    used"). They may be of the interval, so they stop the rule but declare nothing."""
    out: list[Named] = []
    for before, s in zip(paper.sentences, paper.sentences[1:]):
        if (before.source == s.source and _INTERVAL.search(before.text) and _named(before) and not _INTERVAL.search(s.text)
                and not re.search(r"(?i)\btest(?:s|ed)?\b|\bcompar|\bp[- ]values?\b|\bmodels?\b", s.text)):
            out += _named(s)
    return out


def ci_method(c: Comparison[Verified], metric: str, paper: Paper) -> Declaration:
    """`method`: the one the paper names for this metric's interval."""
    named = named_methods(c, paper)
    mine = [n for n in named if metric in n[4]]
    unknown = [q for q in c.ci_method if not _names_none(q, paper) and not any(quotes(q, s, a, b) for s, a, b, *_ in named)]
    used: list[Named] = []
    for o in _limits(c, metric):
        near = [n for n in mine if paper.about(n[0], o)]
        odd = [q for q in unknown if paper.about(paper.at(q), o)]
        if not near:
            odd = unknown
            near = [n for n in mine if paper.paper_wide(n[0])]
        if odd:
            return stopped(CI_METHOD, "no-pattern", repr(odd[0].found))
        if not near:
            elsewhere = [q for q in c.ci_method if any(quotes(q, s, a, b) for s, a, b, *_ in mine)]
            return stopped(CI_METHOD, "stated-elsewhere" if elsewhere else "not-stated", repr(elsewhere[0].found) if elsewhere else "")
        used += near
    methods = sorted({n[3] for n in used})
    sentences = {n[0] for n in used}
    methods = sorted({*methods, *(n[3] for n in _in_the_next_sentence(paper) if metric in n[4]
                                  and any(n[0].source == s.source for s in sentences))})
    if len(methods) > 1:
        return stopped(CI_METHOD, "methods-differ", ", ".join(methods))
    places = tuple(dict.fromkeys(q.source for q in c.ci_method if any(quotes(q, s, a, b) for s, a, b, *_ in used)))
    if not places:
        return stopped(CI_METHOD, "not-stated")
    return Declared(CI_METHOD, {"method": methods[0]}, {"method": places})


# --- The level -------------------------------------------------------------------------------

_LEVEL = re.compile(
    r"(?i)(?<![\d.])(\d{2}(?:\.\d+)?)\s?(?:%|per ?cent)[- ]?(?:(?:two|one)-sided |exact |wilson |wald |binomial )?"
    r"(?:C\.?I\.?s?\b|conf\b|confidence|credib\w+)|"
    # "90% two-sided Clopper-Pearson intervals": words between, so only what can be a level.
    r"(?<![\d.])((?:80|90|95|98|99)(?:\.\d+)?|97\.5)\s?(?:%|per ?cent)[- ]"
    r"(?:(?!(?:and|or|of|in|with|for|using|by|had|has|were|was|is|to|on|at|the|a|sensitivity|specificity|power)\b)[\w'-]+ ){1,3}"
    r"(?:C\.?I\.?s?\b|conf\b|confidence|credib\w+)|"
    # After it, only what can be a level, and no first limit ("CI 80% to 90%").
    r"\b(?:C\.?I\.?s?|conf(?:idence|\.)? (?:intervals?|limits?|levels?)(?: \(C\.?I\.?s?\))?)(?:\s?[,:(\[])?\s?(?:(?:were|was|is|are|set|at|of|the) ){0,4}[(\[]?"
    r"((?:80|90|95|98|99)(?:\.\d+)?|97\.5)\s?%(?!\s?(?:-|to\b|and\b|[,;/]\s?\d))|"
    r"\bconfidence (?:levels?|coefficients?) (?:(?:was|were|is|set|at|of|=) ?){0,3}(0?\.[89]\d*)(?!\d)")
_OTHER_LEVEL = re.compile(
    r"(?i)\b(?:bonferroni|simultaneous|(?:multiplicity|multiple[- ]\w+)[- ]adjusted|one-sided)\b[^.;]{0,40}\b(?:confidence|CIs?)\b|"
    r"\bconfidence intervals?\b[^.;]{0,40}\b(?:bonferroni|simultaneous)")


def _levels(text: str) -> list[float]:
    """The levels a text gives, and 0 for an interval that is no plain one
    (one-sided, adjusted for several comparisons)."""
    return [round(100 * float(m[4]), 6) if m[4] else float(m[1] or m[2] or m[3]) for m in _LEVEL.finditer(text)] + [0.0] * bool(_OTHER_LEVEL.search(text))


def ci_level(c: Comparison[Verified], metric: str, paper: Paper) -> Declaration:
    """`level_95`, unless something says otherwise."""
    places: list[Pointer] = []
    for o in _limits(c, metric):
        for ring in paper.around(o):
            stated = [(n, level) for n in ring for level in _levels(n.text)]
            if other := [n for n, level in stated if level != 95]:
                return stopped(CI_LEVEL, "other-level", repr(other[0].text))
            if stated:
                places += [n.source for n, _ in stated]
                break
        else:
            for s in paper.sentences:
                if any(level != 95 for level in _levels(s.text)):
                    return stopped(CI_LEVEL, "other-level", repr(s.text))
            if odd := [q for q in c.ci_level if not re.search(r"\b0?\.?95\b", q.found)]:
                return stopped(CI_LEVEL, "other-level", repr(odd[0].found))
    return Declared(CI_LEVEL, {"level_95": True}, {"level": tuple(dict.fromkeys(places))})


# --- One result per patient ------------------------------------------------------------------

_PERSON = r"(?:patient|participant|subject|person|individual|case|wom[ae]n|m[ae]n|child)"
_UNIT = (rf"(?:{UNIT}|{UNIT_PLURAL_ONLY}|stenosis|ovary|slide|arter(?:y|ie)|territor(?:y|ie)|region|quadrant|sector|side|limb|leg|"
         r"foot|ear|site|biops(?:y|ie)|core|graft|implant|lobe|station|frame|video)")
_PER_PATIENT = re.compile(rf"(?i)\b(?:per|by)[- ]{_PERSON}\b|\b{_PERSON}[- ](?:level|based|wise)\b|\bone \w+ (?:per|from each) {_PERSON}\b")
_PER_UNIT = re.compile(
    rf"(?i)\bper[- ](?:\w+[- ])?{_UNIT}(?:e?s)?\b|\b({_UNIT})[- ]by[- ]\1\b|\b{_UNIT}[- ](?:level|wise)\b|"
    r"\bfor (?:each|every) (?:\w+ )?(?:lesion|nodule|eye|vessel|segment|joint|node|tumou?r|polyp|tooth|breast)\b|"
    rf"\b{_UNIT}[- ]based analys|\b(?:lesion|segment|vessel|eye|nodule)[- ]based\b|\b{_UNIT}e?s,? \(?n\s?=\s?\d|"
    rf"\b{_UNIT}e?s? (?:was|were|as|is) the units? of (?:analysis|observation)")
_SEVERAL = re.compile(
    rf"(?i)\bcluster(?:ed|ing)? (?:data|nature|of|within|effect|analys|bootstrap|robust|by {_PERSON})|\bclustered\b|\bcluster-|"
    r"\bGEEs?\b|\bgenerali[sz]ed estimating equation|\b(?:random|mixed)[- ](?:effects?|models?)\b|\brao[- ]scott|\bobuchowski|"
    rf"\b(?:within|intra)[- ]{_PERSON}\b|\bnon-?independen(?:t|ce)|\bmulti-?level\b|\bboth (?:eyes|ears|knees|hips|breasts|kidneys|sides)\b|"
    rf"\b(?:multiple|several|more than one|two or more|(?:up to|at least) \w+) {_UNIT}e?s?\b[^.;]{{0,30}}\b(?:per|from|in|of) "
    rf"(?:\w+ )?{_PERSON}")
# "120 lesions in 90 patients", "120 lesions (90 patients)", "90 patients had 120 lesions": equal numbers are one each.
_N = r"(\d{1,3}(?:[, ]\d{3})+|\d+)"
_N_WORDS = (r"((?:(?:twen|thir|for|fif|six|seven|eigh|nine)ty(?:[- ]\w+)?|(?:\w+ )?hundred(?: and)?(?: \w+)?|"
            r"(?:ten|eleven|twelve|\w+teen))\b)")
_IN_PATIENTS = (
    re.compile(rf"(?i)(?<![\d.,]){_N} (?:[\w-]+ ){{0,3}}?{_UNIT}e?s?(?: (?:\w+ ){{0,3}}?(?:in|from|of|among) |\s?[(\[]\s?(?:(?:in|from|of) )?)"
               rf"(?:the )?{_N} (?:[\w-]+ ){{0,3}}?{_PERSON}"),
    re.compile(rf"(?i)(?<![\d.,]){_N} (?:[\w-]+ ){{0,3}}?{_PERSON}s?(?: (?:\w+ ){{0,2}}?(?:had|with|having|provided|contributed|yielded) |\s?[(\[]\s?)"
               rf"(?:a total of )?{_N} (?:[\w-]+ ){{0,3}}?{_UNIT}"),
    re.compile(rf"(?i)\bin (?:the |these )?{_N} (?:[\w-]+ ){{0,3}}?{_PERSON}s?,? (?:a total of )?{_N} (?:[\w-]+ ){{0,3}}?{_UNIT}"),
    # A number in words is not compared: "100 nodules from eighty patients".
    re.compile(rf"(?i)(?<![\d.,]){_N} (?:[\w-]+ ){{0,3}}?{_UNIT}e?s? (?:\w+ ){{0,3}}?(?:in|from|of|among) (?:the )?{_N_WORDS} "
               rf"(?:[\w-]+ ){{0,3}}?{_PERSON}"),
)
_ADJECTIVES = rf"(?:(?!(?:{_PERSON}|had|have|has|with|without|and|or|of|in|on|from|to|were|was|are|did|who|for|by)(?:s|en)?\b)[\w-]+ ){{0,4}}"
_COUNTED = re.compile(rf"(?i)^\s?{_ADJECTIVES}{_UNIT}e?s\b")
# "Of 100 eyes, 50 had glaucoma": what a number is a part of.
_PART_OF = re.compile(rf"(?i)\b(?:of|among) (?:the |these )?{_N} {_ADJECTIVES}{_UNIT}e?s\b[^.;]*$")


def _several(text: str) -> str:
    """The words saying that a patient may give more than one result."""
    if m := _PER_UNIT.search(text) or _SEVERAL.search(text):
        return m[0]
    for m in (m for p in _IN_PATIENTS for m in p.finditer(text)):
        if re.sub(r"\D", "", m[1]) != re.sub(r"\D", "", m[2]):
            return m[0]
    return ""


def one_per_patient(c: Comparison[Verified], metric: str, paper: Paper) -> Declaration:
    """`one_result_per_patient`, unless something says otherwise."""
    def stop(words: str) -> NotDeclared:
        return stopped(ONE_PER_PATIENT, "clustered", repr(words))

    for f in ("n_pos", "n_neg", "n_total", "tp", "fp", "fn", "tn"):
        for o in getattr(c, f):
            context = flat(o.context or "")
            if m := _COUNTED.search(context[o.end:]):
                return stop(o.found + m[0])
            if m := _PART_OF.search(SENTENCE_END.split(context[:o.start])[-1]):
                return stop(m[0] + o.found)
    places: list[Pointer] = []
    for o in _limits(c, metric):
        for ring in paper.around(o):
            if hit := next((h for n in ring if (h := _several(n.text))), ""):
                return stop(hit)
            if patient := [n.source for n in ring if _PER_PATIENT.search(n.text)]:
                places += patient
                break
        else:
            if hit := next((h for s in paper.sentences if (h := _several(s.text))), ""):
                return stop(hit)
            if odd := [q for q in c.analysis_unit if not re.search(rf"(?i)\b{_PERSON}", q.found)]:
                return stop(odd[0].found)
    return Declared(ONE_PER_PATIENT, {"one_result_per_patient": True}, {"unit": tuple(dict.fromkeys(places))})

