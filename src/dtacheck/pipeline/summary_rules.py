"""The rules that derive a declaration for a summary (a Table 1 row), in the
frame of rules.py (ADR 0015, declaration source *rule*; agreed on issue #49).

**`stated-limits`** (rule 3: `stated` bounds for `sd-or-se`, limits for
`summary-order`). The places quoted in the summary's `limits` give the lowest
and highest value possible when:

- the words quoted state, by a fixed pattern, a possible range ("ranges from
  0 to 20", "possible range 0-20") or an age limit in years ("aged 18 or
  older", "aged 18 to 75 years");
- the same variable is named there and in the row. For a range, the words
  right before it are the row's variable and nothing more ("The symptom
  score (SS) ranges from"): "the pain subscale of the symptom score" is
  another variable. For an age limit, the row's variable is age itself, not
  "age at diagnosis";
- an age limit is a condition for taking part ("were eligible", "we
  included"), for everyone.

Only the sentence that holds the words is read. Stopped by: an observed
range ("ranged", "in our sample", "were aged 23 to 45", or an age range that
starts at the row's own minimum, rounded), one group only ("controls were aged ..."), a
range per item, subscale or category ("mild: 0 to 4"), several limits in
one sentence, places that differ, another unit, and values that are adjusted,
transformed or a change.

An upper age limit X includes someone aged X and eleven months, so the bound
is X + 1. A strict limit ("older than 18") is taken as the inclusive one.
`sd-or-se` needs both ends, and the spread labelled an SD where it is printed.

**`integer-items`** (rule 4: `integer_data` for `grim` and `grimmer`). The
places quoted in the summary's `scoring` make a mean one of whole numbers
when:

- the words quoted state, by a fixed pattern, how many items there are and
  that each is scored in whole numbers ("10 items, each scored 0-3");
- the same variable is named there and in the row, as for a range;
- n is printed in the value's cell or its own table row, and is no other
  group's or variable's: one missing score under a header's n makes an
  honest mean look impossible.

`items` is 1 only if the sentence says the score is a sum or total and its
place nowhere speaks of an average; otherwise the number of items, the finer
grid. The whole place and what is printed around the value are read for what
stops the rule: values adjusted, weighted, standardised, transformed, imputed
or prorated; half points, visual analogue scales, items scored above 10,
something else that goes into the score ("and the temperature");
averages over raters or occasions. `grimmer` needs the spread labelled an SD.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable, Mapping, Sequence, TypeVar

from dtacheck.checks._grim import PrintedGrain
from dtacheck.pipeline.occurrences import printed_values
from dtacheck.pipeline.rules import (
    _ADJUSTED,
    _WEIGHTED,
    Blocker,
    Declaration,
    Declared,
    Facts,
    NotDeclared,
    _ns,
    stopped,
)
from dtacheck.pipeline.words import SENTENCE_END
from dtacheck.reported import TWICE_ROUNDED, Reported, decimal_text
from dtacheck.schema.provenance import Verified, normalise
from dtacheck.schema.record import SUMMARY_VALUE_FIELDS, FrequencyGroup, Pointer, Summary

__all__ = ["INTEGER_ITEMS", "STATED_LIMITS", "mean_could_fail", "mean_items", "order_limits", "own_n", "spread_items",
           "spread_limits"]

STATED_LIMITS = "stated-limits"
INTEGER_ITEMS = "integer-items"

T = TypeVar("T")


# --- The row ---------------------------------------------------------------------------------

_WORD = re.compile(r"\w+(?:[-'/]\w+)*|[(),:;]")
# Words of a label that say how or in what a variable is reported, not which
# it is. Units that are not years stay, so they must be in the statement too.
_REPORTING = frozenset(
    "mean median average sd s.d se sem iqr interquartile standard deviation error range min max minimum maximum n no "
    "years year yrs yr y score scores scale scales total point points value values the a an of in and or".split())
_DERIVED = re.compile(r"(?i)\b(?:changes?|differences?|delta|corrected|transformed|normali[sz]ed|log(?:arithm\w*|10|2)?|ln|"
                      r"percentiles?|quantiles?|[tz][- ]?scores?|least[- ]squares|LS)\b|Δ")
_NOTE_ON_VALUES = re.compile(r"(?i)\b(?:scores?|means?|data)\b")
_SE = re.compile(r"\bS\.?E\.?M?\b|(?i:\bstandard errors?\b)")
_SD = re.compile(r"\bs\.?d\.?s?\b|(?i:\bstandard deviations?\b)|\bS\.?D\.?s?\b")


def _words(text: str) -> frozenset[str]:
    """The words of a label that name a variable, in lower case and without
    a plural s."""
    words = (w.lower() for w in _WORD.findall(normalise(text)))
    return frozenset(_singular(w) for w in words if w not in _REPORTING and any(c.isalpha() for c in w))


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _sentence(o: Verified) -> str:
    """The sentence (or sentences) of its place that hold the words found,
    normalised."""
    text = o.context or o.found
    ends = [m.end() for m in SENTENCE_END.finditer(text)]
    start = max((e for e in ends if e <= o.start), default=0)
    return normalise(text[start:min((e for e in ends if e >= o.end), default=len(text))])


@dataclass(frozen=True)
class _Row:
    """What is printed around a summary's values."""

    names: tuple[frozenset[str], ...]  # the words naming its variable, per place that names it
    labels: tuple[str, ...]  # its name as printed, and the labels of the table rows of its values
    above: tuple[str, ...]  # headings and headers over its values
    values: tuple[str, ...]  # the cells of its values, or the sentences
    notes: tuple[str, ...]  # captions and footnotes of its tables

    @classmethod
    def of(cls, row: Summary[Verified]) -> _Row:
        printed: list[Verified] = [o for f in SUMMARY_VALUE_FIELDS if f != "n" for o in getattr(row, f)]
        around = [o.around for o in printed if o.around is not None]
        labels = _distinct(t for a in around for t in a.row_labels)
        group = frozenset(w for q in row.qualifiers for o in q.value for w in _words(o.context or o.text))
        # In a table whose rows are groups, a row's label is the group.
        beside = frozenset(w for t in labels for w in _words(t)) - group
        named = [o.context or o.text if o.source.kind == "cell" else o.text for o in row.variable]
        return cls(
            names=_distinct(_words(t) | beside for t in named), labels=_distinct([*named, *labels]),
            above=_distinct(t for a in around for t in (*(h for _, h in a.headings), *a.column_headers)),
            values=_distinct(_sentence(o) if o.source.kind == "text" else normalise(o.context or o.text) for o in printed),
            notes=_distinct(t for a in around for t in a.notes))

    def altered(self) -> str:
        """The words saying the values are not the variable's own: adjusted,
        weighted, transformed or a change; empty if none do."""
        near = [*self.labels, *self.above, *self.values]
        found = [t for t in near if _WEIGHTED.search(t) or _ADJUSTED.search(normalise(t)) or _DERIVED.search(t)]
        found += [t for t in self.notes if _WEIGHTED.search(t)
                  or _NOTE_ON_VALUES.search(t) and (_ADJUSTED.search(normalise(t)) or _DERIVED.search(t))]
        return found[0] if found else ""


def _distinct(items: Iterable[T]) -> tuple[T, ...]:
    return tuple(dict.fromkeys(items))


# --- What a statement is about ---------------------------------------------------------------

# Words that may stand between a variable's name and what is stated of it
# without making it another variable.
_BETWEEN = frozenset("the a an total overall score scores scale questionnaire index instrument tool value values which that "
                     "is are has have can may could ( , : its".split())
_ARTICLE = frozenset("the a an our this (".split())
_OF = frozenset("of on for in".split())
_WHOLE_OF = frozenset("score scores sum total value values".split())  # "scores on the symptom score", not "part of"
_ABBREVIATION = re.compile(r"\(\s?[A-Z][A-Za-z]*[A-Z0-9-]*\s?\)")
_N_ITEM = re.compile(r"^\d+-item$")


def _about(text: str, names: Sequence[frozenset[str]], between: frozenset[str] = _BETWEEN) -> bool:
    """Whether the words end with the row's variable and nothing else: its
    whole name, and no word more ("WOMAC pain score" is not "pain score",
    nor the reverse)."""
    def ends_with(name: frozenset[str]) -> bool:
        kept = _ABBREVIATION.sub(lambda m: m[0] if _words(m[0]) & name else " ", text)
        words = [w.lower() for w in _WORD.findall(kept)]
        found: set[str] = set()
        first = len(words)
        for i in range(len(words) - 1, -1, -1):
            if (w := _singular(words[i])) in name:
                found.add(w)
                first = i
            elif words[i] not in between:
                break
        if not name or found != name:
            return False
        rest = words[:first]
        while rest and rest[-1] in ("total", "overall"):
            rest.pop()
        article = bool(rest) and rest[-1] in _ARTICLE
        while rest and rest[-1] in _ARTICLE:
            rest.pop()
        if rest and rest[-1] in _OF:
            return len(rest) == 1 or rest[-2] in _WHOLE_OF
        return not rest or article or rest[-1] in "),:;" or bool(_N_ITEM.match(rest[-1]))

    return any(ends_with(name) for name in names)


# --- Rule 3: stated limits -------------------------------------------------------------------

_NUMBER = r"(?<![\d.])-?\d+(?:\.\d+)?(?!\.?\d)"
_ANCHOR = r"(?:\s?\([^()]{1,60}\))?"  # "0 (no symptoms) to 20 (worst)"
_TO = r"\s?(?:to|and|-)\s?"
_ENDS = rf"(?P<lo>{_NUMBER}){_ANCHOR}{_TO}(?P<hi>{_NUMBER})"
_POSSIBLE = r"(?:possible|theoretical|potential) (?:total |score )?range"
# Not the noun of "a range from 3 to 18 was seen".
_RANGE = re.compile(rf"(?i)\b(?:(?<!\ba )(?<!\bthe )(?<!\bwith )ranges? (?:from|between)"
                    rf"|{_POSSIBLE}(?:,|:| is| from| of)?|{_POSSIBLE} (?:of|for) (?P<of>[^.;,]{{1,60}}?) (?:is|was|are)(?: from)?)"
                    rf"\s{_ENDS}")
_OBSERVED = re.compile(r"(?i)\b(?:ranged|observed|recorded|obtained|in (?:our|this|the) (?:sample|study|cohort|series)|"
                       r"(?:table|fig(?:ure)?\.?) \d|median|IQR)\b")
_PER_ITEM = re.compile(r"(?i)\b(?:each|every|per|sub-?(?:scales?|scores?)|domains?|dimensions?|components?|questions?|"
                       r"(?<!\d-)(?<!\d )items?)\b")
# The range of one category ("mild when it ranges from 0 to 4", "0 to 4
# indicates mild disease"), by the words before the range or right after it.
_BAND_BEFORE = re.compile(r"(?i)\b(?:if|when|where|normal\w*|abnormal\w*|mild\w*|moderate\w*|severe\w*|low\w*|high\w*|"
                          r"defin\w+|categor\w+|class\w*)\b")
_BAND_AFTER = re.compile(r"(?i)^,? ?(?:in|for|if|when|among|at|is|are|was|were|=|(?:which |that )?(?:indicat|defin|represent|"
                         r"denot|correspond|suggest|mean)\w*)(?!\w)")
_LENGTH = re.compile(r"(?i)\b(?:mm|cm)\b|%")
_ONE_GROUP = re.compile(
    r"(?i)\b(?:controls?|cases?|healthy|volunteers?|donors?|wom[ae]n|m[ae]n|males?|females?|pregnan\w*|child(?:ren)?|boys?|"
    r"girls?|relatives|siblings|groups?|arms?|sub-?groups?|subset|strat\w+|derivation|validation|training|"
    r"of (?:whom|these|which)|among|those)\b")

_YEARS = r"(?:[ -]?(?:years?|yrs?|y)\b(?: of age| old)?)?"
_AGE = r"(?<![\d.])\d+(?:\.\d+)?(?!\.?\d)"
_OLD = r" (?:years?|yrs?) (?:of age|old)"
_AT_LEAST = r"(?:at least|over|above|older than|≥|>=|>)"
_AT_MOST = r"(?:up to|at most|under|below|younger than|≤|<=|<)"
_AGE_LIMIT = re.compile(
    rf"(?i)\b(?:age[sd]?|aging) ?(?:(?:of|from|between|limits?|was|is|:|,) ?)*(?:"
    rf"(?P<lo1>{_AGE}){_YEARS}{_TO}(?P<hi1>{_AGE}){_YEARS}(?! ?(?:months?|weeks?|days?)\b)"
    rf"|(?P<lo2>{_AGE}){_YEARS} (?:or|and) (?:older|over|above|more)\b|{_AT_LEAST} ?(?P<lo3>{_AGE}){_YEARS}(?! ?(?:months?|weeks?|days?)\b)"
    rf"|(?P<hi2>{_AGE}){_YEARS} (?:or|and) (?:younger|under|below|less)\b|{_AT_MOST} ?(?P<hi3>{_AGE}){_YEARS}(?! ?(?:months?|weeks?|days?)\b))"
    rf"|\bbetween (?P<lo4>{_AGE}) and (?P<hi4>{_AGE}){_OLD}\b|(?P<lo5>{_AGE}){_TO}(?P<hi5>{_AGE}){_OLD}\b"
    rf"|(?P<lo6>{_AGE}) (?:years?|yrs?)(?: of age| old)? (?:or|and) older\b|{_AT_LEAST} ?(?P<lo7>{_AGE}){_OLD}\b"
    rf"|{_AT_MOST} ?(?P<hi6>{_AGE}){_OLD}\b")
_TAKING_PART = re.compile(r"(?i)\b(?:eligib\w+|inclusion|includ(?:ed?|ing)|enrol\w*|recruit\w*|invit\w+)\b")
_NOT_TAKING_PART = re.compile(r"(?i)\b(?:exclu\w+|ineligible|not|non\w*|except|unless|either|onset|diagnos\w+|surgery|when aged|"
                              r"additional\w*|initially|further|separate\w*)\b")
# The limit held at another time than the table's ages, or of who could be drawn.
_ANOTHER_TIME = re.compile(r"(?i)\bfollowed (?:up )?(?:for|until|over)\b|\bfollow-up\b|\bbaseline\b|\bcohort of\b|\bregist(?:er|ry)\b|"
                           r"\bfirst (?:screening|visit|examination|round)\b|\blater\b|\bextended\b")
_BARE_LIMIT = re.compile(r"(?i)(?:≥|≤|>=|<=|>|<) ?\d+(?:\.\d+)? ?(?:years?|yrs?|y)\b")
_ALSO = re.compile(r"(?i)\bor,? (?:if|those|under|over|at|with|were|age[ds]?|younger|older|\d+)\b")
# "The patients were aged 23 to 45", "150 patients aged 23 to 45": the sample.
_WERE = re.compile(r"(?i)(?<!\bthey )(?<!\bwho )(?<!\bcriteria )(?<!\bcriterion )\b(?:were|was|are|is) $")
_SAMPLE_AGE = re.compile(r"(?i)\b(?:mean|average|age range|aged? ranges?)\b")
_LASTING = re.compile(r"(?i)\b(?:or|for|since|after|with|over|duration of|history of) $")
_COUNTED = re.compile(r"(?i)\b(?:\d+|hundred|(?:twen|thir|for|fif|six|seven|eigh|nine)ty(?:-\w+)?) (?:[\w-]+ ){0,3}"
                      r"(?:patients|participants|subjects|individuals|persons|people|adults)\b")
_PATIENTS = re.compile(r"(?i)\bpatients?\b")
_EVERYONE = re.compile(r"(?i)\b(?:participants|subjects|individuals|persons|people|adults|volunteers)\b")
_HEALTHY = re.compile(r"(?i)\b(?:controls?|healthy|volunteers?|donors?)\b")
_OTHER_AGE_UNIT = re.compile(r"(?i)\b(?:months?|weeks?|days?)\b")

Limits = tuple[str | None, str | None]


def _limits(row: Summary[Verified], facts: Facts) -> tuple[Limits, tuple[Pointer, ...]] | NotDeclared:
    """The lowest and highest value possible (None: not stated), and the
    places stating them. A place that does not qualify is passed over if
    another does; those that do must agree."""
    if not row.limits:
        return stopped(STATED_LIMITS, "not-stated")
    around = _Row.of(row)
    if altered := around.altered():
        return stopped(STATED_LIMITS, "weighted", repr(altered))
    age = any(name - {"patient", "participant"} == {"age"} for name in around.names)
    found: list[tuple[Limits, Pointer]] = []
    why: list[NotDeclared] = []
    for o in row.limits:
        got = _age_limits(o, around, facts) if age else _range(o, around)
        if isinstance(got, NotDeclared):
            why.append(got)
        else:
            found.append((got, o.source))
    if not found:
        return why[0]
    ends = [_distinct(ends[k] for ends, _ in found if ends[k] is not None) for k in (0, 1)]
    if any(len({Fraction(v) for v in end if v is not None}) > 1 for end in ends):
        return stopped(STATED_LIMITS, "limits-differ", "; ".join(" and ".join(map(str, end)) for end in ends if len(end) > 1))
    lo, hi = (end[0] if end else None for end in ends)
    if lo is not None and hi is not None and Fraction(lo) >= Fraction(hi):
        return stopped(STATED_LIMITS, "limits-differ", f"{lo} is not below {hi}")
    if age and lo is not None and hi is not None and any(
            0 < Fraction(lo) - Reported(v).exact().lo <= TWICE_ROUNDED for v in printed_values(row, "minimum")):
        # "We included patients aged 20 to 80" may tell the ages seen, 19.8
        # to 80.3 in the table (rounded once or twice): no limit the minimum
        # could break.
        return stopped(STATED_LIMITS, "observed-range", f"{lo} is the row's own minimum, rounded")
    return (lo, hi), _distinct(p for _, p in found)


def _matches(pattern: re.Pattern[str], o: Verified, sentence: str) -> list[re.Match[str]]:
    """The pattern's matches in the sentence that the words quoted are part
    of; none if the words quoted do not match it themselves."""
    quoted = normalise(o.text)
    at = sentence.find(quoted)
    if at < 0 or not pattern.search(quoted):
        return []
    return [m for m in pattern.finditer(sentence) if m.start() < at + len(quoted) and at < m.end()]


def _range(o: Verified, row: _Row) -> Limits | NotDeclared:
    """A possible range of the row's variable, stated at one place."""
    sentence = _sentence(o)
    if o.source.kind == "cell" and not (o.header or o.row_label) or re.search(r"(?i)\branged\b", sentence):
        return stopped(STATED_LIMITS, "observed-range", repr(sentence))
    if not (matches := _matches(_RANGE, o, sentence)):
        return stopped(STATED_LIMITS, "no-pattern", repr(o.text))
    if len(matches) > 1 or re.search(r"(?i)\brespectively\b", sentence):
        return stopped(STATED_LIMITS, "several-limits", repr(sentence))
    for blocker, pattern in (("observed-range", _OBSERVED), ("one-group", _ONE_GROUP), ("per-item", _PER_ITEM)):
        if pattern.search(sentence):
            return stopped(STATED_LIMITS, blocker, repr(sentence))  # type: ignore[arg-type]
    (m,) = matches
    if _BAND_BEFORE.search(sentence[:m.start()]) or _BAND_AFTER.search(sentence[m.end():]):
        return stopped(STATED_LIMITS, "per-item", repr(sentence))
    if _LENGTH.match(sentence[m.end():].lstrip()) or any(_LENGTH.search(t) for t in (*row.labels, *row.above, *row.values)):
        return stopped(STATED_LIMITS, "other-scale", repr(sentence))
    if not _about(m["of"] or sentence[:m.start()], row.names):
        return stopped(STATED_LIMITS, "not-named", repr(sentence))
    return m["lo"], m["hi"]


def _age_limits(o: Verified, row: _Row, facts: Facts) -> Limits | NotDeclared:
    """An age limit in years for everyone in the study, stated at one place."""
    sentence = _sentence(o)
    if not (matches := _matches(_AGE_LIMIT, o, sentence)):
        return stopped(STATED_LIMITS, "no-pattern", repr(o.text))
    if _ONE_GROUP.search(sentence) or (_PATIENTS.search(sentence) and not _EVERYONE.search(sentence) and _has_healthy(facts)):
        return stopped(STATED_LIMITS, "one-group", repr(sentence))
    if len(list(_AGE_LIMIT.finditer(sentence))) > 1 or len(_BARE_LIMIT.findall(sentence)) > 1:
        return stopped(STATED_LIMITS, "several-limits", repr(sentence))
    (m,) = matches
    if _WERE.search(sentence[:m.start()]) or _COUNTED.search(sentence) or _OBSERVED.search(sentence) or _SAMPLE_AGE.search(sentence):
        return stopped(STATED_LIMITS, "observed-range", repr(sentence))
    if (not _TAKING_PART.search(sentence) or _NOT_TAKING_PART.search(sentence) or _ANOTHER_TIME.search(sentence) or _ALSO.search(sentence[m.end():])
            or _LASTING.search(sentence[:m.start()])):
        return stopped(STATED_LIMITS, "not-eligibility", repr(sentence))
    if hits := [t for t in (*row.labels, *row.values, *(re.sub(r"\d+[- ]\w+", "", t) for t in row.above),
                            *(t for t in row.notes if re.search(r"(?i)\bages?\b", t))) if _OTHER_AGE_UNIT.search(t)]:
        return stopped(STATED_LIMITS, "other-scale", repr(hits[0]))
    ends = {k[:2]: v for k, v in m.groupdict().items() if v is not None}
    return ends.get("lo"), decimal_text(Fraction(ends["hi"]) + 1) if "hi" in ends else None


def _has_healthy(facts: Facts) -> bool:
    """Whether some row of the paper is of people who are not patients."""
    items: list[Summary[Verified] | FrequencyGroup[Verified]] = [
        *facts.record.summaries, *(g for t in facts.record.frequency_tables for g in t.groups)]
    return any(_HEALTHY.search(o.context or o.text) for item in items for q in item.qualifiers for o in q.value)


def _on_percent(values: Mapping[str, str]) -> bool:
    return any(Reported(v).is_percent for v in values.values())


def order_limits(row: Summary[Verified], facts: Facts, values: Mapping[str, str]) -> Declaration:
    """Rule 3 for `summary-order`: either end, or both."""
    limits = _limits(row, facts)
    if isinstance(limits, NotDeclared):
        return limits
    if _on_percent(values):
        return stopped(STATED_LIMITS, "other-scale", "the row's values are percentages")
    (lo, hi), places = limits
    return Declared(STATED_LIMITS, {k: v for k, v in (("lower_bound", lo), ("upper_bound", hi)) if v is not None},
                    {"limits": places})


def spread_limits(row: Summary[Verified], facts: Facts, values: Mapping[str, str]) -> Declaration:
    """Rule 3 for `sd-or-se`: both ends, and the spread labelled an SD."""
    limits = _limits(row, facts)
    if isinstance(limits, NotDeclared):
        return limits
    if _on_percent(values):
        return stopped(STATED_LIMITS, "other-scale", "the row's values are percentages")
    (lo, hi), places = limits
    if lo is None or hi is None:
        return stopped(STATED_LIMITS, "one-limit")
    labelled = _labelled_sd(row)
    if not labelled:
        return stopped(STATED_LIMITS, "no-sd-label")
    return Declared(STATED_LIMITS, {"labelled": "sd", "lower_bound": lo, "upper_bound": hi, "bounds": "stated"},
                    {"limits": places, "SD stated": labelled})


def _labelled_sd(row: Summary[Verified]) -> tuple[Pointer, ...]:
    """The places of the SD that say it is one; none if at any place the
    nearest words about it say SE. An extractor putting it in the field `sd`
    is not enough: an SE taken for an SD would be tested as one."""
    out = []
    for o in row.sd:
        own = _sentence(o) if o.source.kind == "text" else o.context or ""
        around = [own] if o.around is None else [own, " ".join(o.around.row_labels), *reversed(o.around.column_headers),
                                                 *(h for _, h in reversed(o.around.headings)), " ".join(o.around.notes)]
        nearest = next((t for t in around if _SD.search(t) or _SE.search(t)), "")
        if _SE.search(nearest):
            return ()
        if nearest:
            out.append(o.source)
    return tuple(out)


# --- Rule 4: items scored in whole numbers ---------------------------------------------------

_NUMERALS = {w: k for k, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
    "nineteen twenty".split(), 1)}
_WHOLE = r"(?<![\d.])\d+(?!\.?\d)"
_LINK = r"(?:[ ,(]|\b(?:each|all|of|which|them|that|are|is|were|was|being|item|and)\b)*"
_ITEMS = re.compile(
    rf"(?i)\b(?P<k>\d+|{'|'.join(_NUMERALS)}) (?:[\w-]+ )?items?\b(?: (?:of|in|on) (?P<of>[^.;,()]{{1,60}}?))?{_LINK}"
    r"\b(?:scored|rated|graded|coded)\b(?: (?:in|as) (?:whole (?:numbers|points)|integers)\b"
    rf"|(?: (?:as|from|between|with|on a scale (?:of|from)))? {_WHOLE}{_ANCHOR}\s?(?:to|-|,|or|and)\s?(?P<top>{_WHOLE}))")
_CONSISTS = _BETWEEN | frozenset("consists consist consisting comprises comprise contains contain includes include with of sum "
                                 "sums made up".split())
_MAX_ITEM_SCORE = 10  # above it an item is likely a slider or a percentage
_NOT_WHOLE = re.compile(r"(?i)\bhal(?:f|ves)\b|\bdecimals?\b|\bvisual[ -]analog|\bVAS\b|\bmm\b|\bcontinuous\b|\bslider")
_HALF_POINT = re.compile(r"\b\d*\.5\b")
_TRANSFORMED = re.compile(r"(?i)\b(?:adjusted|weight(?:ed|s|ing)|standardi[sz]\w+|corrected|transform\w+|normali[sz]\w+|"
                          r"[tz][- ]?scores?|imput\w+|pro-?rat\w+|rescal\w+|convert\w+|multipl\w+|divid\w+|percent\w*|"
                          r"missing items?)\b")
# Something else may go into the score ("..., and the temperature").
_AND_MORE = re.compile(r"(?i)\b(?:plus|except|additional\w*|as well as|together with)\b|^,? ?(?:and|with) "
                       r"(?!(?:the |its |a )?(?:total|sum|summed|scores?|ranges?|is|are|has) ?)")
_SUM = re.compile(r"(?i)\b(?:sum|sums|summed|summing|added (?:up|together)|total (?:[\w-]+ ){0,2}scores?)\b")
_AVERAGE = re.compile(r"(?i)\b(?:averag\w*|means?)\b")
_RATERS = re.compile(r"(?i)\b(?:raters?|observers?|readers?|assessors?|reviewers?|examiners?|clinicians?|occasions?|visits?|"
                     r"measurements?|sessions?)\b")
_AVERAGED = re.compile(r"(?i)\baverag\w*|\bmean of\b")
_SIZE_HEADER = re.compile(r"(?i)^\W*(?:n|nos?\.?|numbers?(?: of [\w-]+)?|sample size|participants|patients|subjects)\W*$")


def own_n(row: Summary[Verified]) -> list[Verified]:
    """The places of n in the cell of the row's mean, or in its own table
    row (its label included)."""
    means = [o for o in row.mean if o.slots is not None]
    out = []
    for o in row.n:
        if o.slots is None or o.header or o.source.kind != "cell":
            continue
        if any(m.source.kind == "cell" and m.source.table == o.source.table and _same_row(m, o) for m in means):
            out.append(o)
    return out


def _same_row(a: Verified, b: Verified) -> bool:
    assert a.slots is not None and b.slots is not None
    (ra, _, ha, _), (rb, _, hb, _) = a.slots, b.slots
    return ra < rb + hb and rb < ra + ha


def _its_n(row: Summary[Verified], facts: Facts) -> tuple[Pointer, ...] | NotDeclared:
    """The places in the row that print this mean's own n: called n there,
    and no other summary's."""
    places = own_n(row)
    if not places:
        return stopped(INTEGER_ITEMS, "n-not-in-row")
    kept = []
    for o in places:
        text = normalise(o.context or "")
        says_n = normalise(o.text) in map(str, _ns([text])) or (
            text == normalise(o.text) and o.around is not None and any(_SIZE_HEADER.match(h) for h in o.around.column_headers))
        if not says_n:
            return stopped(INTEGER_ITEMS, "n-not-in-row", f"{o.context!r} is not called n")
        if any(m.source == o.source for m in row.mean):
            kept.append(o.source)
            continue
        for other in facts.record.summaries:
            beside = [m for m in other.mean if m.slots is not None and m.source.kind == "cell"
                      and o.source.kind == "cell" and m.source.table == o.source.table and _same_row(m, o)]
            if other.id == row.id or not beside:
                continue
            theirs = own_n(other)
            between = any(_between(o, m, mine) for m in beside for mine in row.mean if mine.slots is not None)
            if not theirs or between or any(t.source == o.source for t in theirs):
                return stopped(INTEGER_ITEMS, "n-of-other-column", f"{o.text} may be the n of {other.id}")
        kept.append(o.source)
    return tuple(kept)


def _between(a: Verified, x: Verified, b: Verified) -> bool:
    assert a.slots is not None and x.slots is not None and b.slots is not None
    lo, hi = sorted((a.slots[1], b.slots[1]))
    return lo < x.slots[1] < hi


def _items(row: Summary[Verified]) -> tuple[int, tuple[Pointer, ...]] | NotDeclared:
    """The number of whole-number scores each participant's is an average
    of (1 for a sum), and the places stating it."""
    if not row.scoring:
        return stopped(INTEGER_ITEMS, "not-stated")
    around = _Row.of(row)
    if altered := around.altered():
        return stopped(INTEGER_ITEMS, "weighted", repr(altered))
    places = [normalise(o.context or o.text) for o in row.scoring]
    printed = [*places, *around.labels, *around.above, *around.values, *around.notes]
    blockers: tuple[tuple[Blocker, list[str]], ...] = (
        ("weighted", [t for t in places if _TRANSFORMED.search(t)]),
        ("not-whole", [t for t in printed if _NOT_WHOLE.search(t)] + [t for t in places if _HALF_POINT.search(t)]),
        ("raters", [t for t in printed if _AVERAGED.search(t) and _RATERS.search(t)]))
    for blocker, hits in blockers:
        if hits:
            return stopped(INTEGER_ITEMS, blocker, repr(hits[0]))
    found: list[tuple[int, bool, Pointer]] = []
    why: list[NotDeclared] = []
    for o in row.scoring:
        sentence = _sentence(o)
        matches = _matches(_ITEMS, o, sentence)
        if len(matches) != 1:
            why.append(stopped(INTEGER_ITEMS, "no-pattern", repr(o.text)))
            continue
        (m,) = matches
        if m["top"] and int(m["top"]) > _MAX_ITEM_SCORE:
            return stopped(INTEGER_ITEMS, "not-whole", f"an item is scored up to {m['top']}")
        if not (_about(m["of"], around.names) if m["of"] else _about(sentence[:m.start()], around.names, _CONSISTS)):
            why.append(stopped(INTEGER_ITEMS, "not-named", repr(sentence)))
            continue
        if _AND_MORE.search(sentence[m.end():]):
            return stopped(INTEGER_ITEMS, "not-whole", f"something else may go into the score: {sentence!r}")
        k = _NUMERALS.get(m["k"].lower()) or int(m["k"])
        if k:
            alone = len(list(_ITEMS.finditer(sentence))) == 1  # else the sum may be of another score's items
            found.append((k, alone and bool(_SUM.search(sentence)), o.source))
    if not found:
        return why[0] if why else stopped(INTEGER_ITEMS, "no-pattern")
    counts = {k for k, _, _ in found}
    if len(counts) > 1:
        return stopped(INTEGER_ITEMS, "items-differ", ", ".join(map(str, sorted(counts))))
    summed = any(s for _, s, _ in found) and not any(_AVERAGE.search(t) for t in places)
    return 1 if summed else counts.pop(), _distinct(p for *_, p in found)


def mean_items(row: Summary[Verified], facts: Facts, values: Mapping[str, str]) -> Declaration:
    """Rule 4 for `grim`."""
    items = _items(row)
    if isinstance(items, NotDeclared):
        return items
    if _on_percent({f: v for f, v in values.items() if f != "n"}):
        return stopped(INTEGER_ITEMS, "weighted", "the row's values are percentages")
    n = _its_n(row, facts)
    if isinstance(n, NotDeclared):
        return n
    k, places = items
    return Declared(INTEGER_ITEMS, {"items": k, "integer_data": True}, {"items": places, "n in the row": n})


def spread_items(row: Summary[Verified], facts: Facts, values: Mapping[str, str]) -> Declaration:
    """Rule 4 for `grimmer`: as for `grim`, and the spread labelled an SD."""
    found = mean_items(row, facts, values)
    if isinstance(found, NotDeclared):
        return found
    labelled = _labelled_sd(row)
    if not labelled:
        return stopped(INTEGER_ITEMS, "no-sd-label")
    return Declared(found.rule, found.inputs, {**found.places, "SD stated": labelled})


def mean_could_fail(row: Summary[Verified]) -> bool:
    """Whether GRIM could fail this mean at its printed decimals and n (ADR
    0012), if its data were whole numbers: a count for the pilot (#49), no
    declaration. Any printed n of the group serves; items = 1."""
    means = [Reported(v) for v in printed_values(row, "mean")]
    ns = [int(v) for v in printed_values(row, "n")]
    return any(0 < n * PrintedGrain.of(m).unit < 1 for m in means if not m.is_percent for n in ns)
