"""The rules on how a comparison's values were made, for `two-by-two` (ADR
0018, 0019, 0020): where its PPV and NPV come from, and whether a sensitivity
or specificity is averaged over readers or folds.

**`ppv-npv-from-sample`**. Quoted words say that PPV and NPV were computed
from a 2x2 table (or from TP and FP), in a sentence that names them. Any
word in the paper of another prevalence stops it (`prevalence-stated`):
Bayes, an assumed, hypothetical or adjusted-for prevalence.

**`ppv-npv-prevalence`**. One prevalence is quoted for PPV and NPV
(`ppv_npv_prevalence`), at a place that covers both and whose words say that
they were computed at it ("assuming a prevalence of 10%"; a header "PPV at
10% prevalence"). Not one observed in the sample, and not one of several.

Silence declares neither, nor does the study's design.

**`averaging`**, for each of the two metrics. The nearest words decide: at the
value (its row label, header, sentence, caption), else under a methods title:

- a mean or average: `averaged`;
- pooled: `pooled` over the folds of one cross-validation, where each
  participant is counted once; `averaged` over readers or repeats, where
  each is counted several times;
- readers or folds quoted, but no word how they were combined, or both of
  the above, or a "±" or SD after the value: `unclear`;
- one reader's own value ("Reader 1", not "All readers"), or one reading
  agreed by several (consensus, majority; if not quoted, in the paragraph
  that describes them): nothing, it is one count.

Averaging that the extractor did not quote still gives `unclear`: a missed
quote must not flag a correct mean (ADR 0019).
"""

from __future__ import annotations

import re
from typing import Literal, Mapping

from dtacheck.pipeline.interval_rules import ONE_PER_PATIENT, covered, one_per_patient
from dtacheck.pipeline.occurrences import printed_values
from dtacheck.pipeline.rules import Declaration, Declared, NotDeclared, stopped
from dtacheck.pipeline.words import Near, Paper, Sentence, flat, quotes
from dtacheck.reported import Reported
from dtacheck.schema.provenance import Verified, place
from dtacheck.schema.record import Comparison, Pointer

__all__ = ["AVERAGING", "averaging", "combined_as", "is_averaged", "one_count_per_patient", "own_prevalence", "ppv_npv_source",
           "prevalence_left_out"]

FROM_SAMPLE = "ppv-npv-from-sample"
AT_PREVALENCE = "ppv-npv-prevalence"
AVERAGING = "averaging"
OWN_PREVALENCE = "own-prevalence"

Averaging = Literal["pooled", "averaged", "unclear"]


# --- PPV and NPV -----------------------------------------------------------------------------

_PREDICTIVE = re.compile(r"(?i)\bpredictive\b|\b(?-i:[PN]PVs?)\b")
_FROM_TABLE = re.compile(
    r"(?i)\b2\s?[x×*]\s?2\b|\btwo[- ]by[- ]two\b|\bcontingency|\bcross[- ]?tabul|\bconfusion matri|\bTP\s?/\s?\(?\s?TP|"
    r"\btrue[- ]positives? (?:results? )?(?:divided|over|/)|\b(?:raw|observed|study) counts\b")
# A prevalence that is not the sample's own. Not "the external validation cohort", which is a sample.
_ASSUMED = re.compile(
    r"(?i)\bassum\w+|\bhypothe\w+|\btheoretical|\bpre-?test prob|\bexpected (?:\w+ )?prevalence|"
    r"\b(?:external|literature|population|national|published|reported)[- ](?:\w+ )?prevalence|"
    r"\bprevalence\b[^.;]{0,40}\b(?:from|in|of) (?:the )?(?:\w+ )?(?:literature|general population)\b")
_OTHER_PREVALENCE = re.compile(
    r"(?i)\bbayes|\bpre-?test prob|\b(?:assum\w+|hypothe\w+|theoretical|expected|projected)\b[^.;]{0,60}\bprevalence|"
    r"\bprevalence[^.;]{0,30}\b(?:assumed|hypothetical)|\bprevalence[- ](?:adjusted|corrected|standardi[sz]ed|weighted)\b(?!,? bias)|"
    r"\b(?:adjust\w+|correct\w+|standardi[sz]\w+) (?:for|to) (?:the |a )?(?:\w+ )?prevalence|"
    r"\b(?:various|different|varying|several|range of|other) (?:\w+ )?prevalences?|\bat (?:an? )?(?:\w+ )?prevalences? of\b")
# PPV was computed at the prevalence: words tied to it ("at a prevalence of", "the prevalence was set at").
_COMPUTED_AT = re.compile(
    r"(?i)\bbayes|\b(?:assum\w+|hypothe\w+|theoretical|at|for|with|if|when|given|using|from|on)\b "
    r"(?:(?!(?:and|or|was|were|is|are)\b)[\w.,%'-]+ ){0,4}?prevalence|\b(?:hypothetical|assumed|theoretical) (?:\w+ )?prevalence|"
    r"\bprevalence (?:(?:was|is|were|to|be|of) |\d[\d.]*\s?%? ){0,3}(?:assumed|set|fixed|taken|hypothe\w+)\b")
_OTHERS_STUDY = re.compile(r"(?i)\b(?:earlier|previous|prior|other|published|past) (?:\w+ )?(?:stud(?:y|ies)|reports?|work|trials?|series)\b")
# Set for the whole paper, PPV named in the sentence or not.
_SET = re.compile(r"(?i)\bprevalence (?:(?:was|is|were|to|be|of) |\d[\d.]*\s?%? ){0,3}(?:assumed|set|fixed|taken)\b(?! from (?:our|the|this))|"
                  r"\bbased on (?:an? |the )?(?:[\w.,%-]+ ){0,2}prevalence\b")
_WEIGHTED_BY = re.compile(r"(?i)\b(?:weighted|scaled|recalculated|recomputed) (?:\w+ ){0,3}prevalence")
# "PPV depends on the prevalence": true of any PPV.
_DEPENDS = re.compile(r"(?i)\b(?:depend\w*|influenced|affected|var(?:y|ies)|function of|sensitive to)\b")
# "5 per 1000", "1 in 20", "(per 1000)": no percentage.
_PER_THOUSAND = re.compile(r"(?i)\bper\s?(?:\d|thousand|million|ten thousand|hundred thousand)|\u2030")
_OUT_OF = re.compile(r"(?i)^\s?(?:/|(?:\w+ )?(?:per|in|of|out of)\b)\s?(?:every )?\d")
_OBSERVED = re.compile(r"(?i)\bobserved|\b(?:our|this|the study|the present|study) (?:sample|study|cohort|population|data)\b|\bin our\b")
_PREVALENCES = re.compile(
    r"(?i)\bprevalences\b|\brespectively\b|\bprevalence[^.;]{0,40}?\d(?:[\d.,]*\d)?\s?%?"
    r"(?:,? (?:and|or|to)|,|\s?-|\s?/)\s?(?:\d[\d.]*\s?%|0?\.\d)")


def ppv_npv_source(c: Comparison[Verified], paper: Paper, values: Mapping[str, str], sample_only: bool = False) -> Declaration | None:
    """`ppv_npv_from_sample` or `ppv_npv_prevalence`, for a call with these
    values (as read). `sample_only`: the check takes no prevalence."""
    printed = [*c.ppv, *c.npv]
    if not printed:
        return None
    if c.ppv_npv_prevalence:
        return None if sample_only else _at_prevalence(c, paper, values)
    if not c.ppv_npv_source:
        return stopped(FROM_SAMPLE, "not-stated")
    stating = [(q, s) for q in c.ppv_npv_source for s in [paper.at(q)]
               if _PREDICTIVE.search(s.text) and any(quotes(q, s, *m.span()) for m in _FROM_TABLE.finditer(s.text))]
    if not stating:
        return stopped(FROM_SAMPLE, "no-pattern", repr(c.ppv_npv_source[0].found))
    for s in paper.sentences:
        if _other_prevalence(s.text):
            return stopped(FROM_SAMPLE, "prevalence-stated", repr(s.text))
    if not all(any(paper.about(s, o) or paper.paper_wide(s) for _, s in stating) for o in printed):
        return stopped(FROM_SAMPLE, "stated-elsewhere", repr(stating[0][0].found))
    return Declared(FROM_SAMPLE, {"ppv_npv_from_sample": True}, {"PPV and NPV": tuple(q.source for q, _ in stating)})


def _other_prevalence(text: str) -> bool:
    """Whether a sentence says that PPV and NPV may be for another
    prevalence than the sample's, also where the extractor quoted none."""
    if re.search(r"(?i)\bkappa|\bPABAK", text):
        return False
    if _OTHER_PREVALENCE.search(text) or _SET.search(text):
        return True
    return bool(_PREDICTIVE.search(text) and (_COMPUTED_AT.search(text) or _WEIGHTED_BY.search(text))
                and not _OBSERVED.search(text) and not (_DEPENDS.search(text) and not re.search(r"\d", text)))


def _said(q: Verified, paper: Paper) -> str:
    """The sentence of a quote; for a table cell its own text with its labels
    and headers ("Prevalence | PPV"), not the table's notes."""
    rings = paper.around(q)
    if q.source.kind != "cell":
        rings = rings[:1]
    elif q.around is not None:
        rings = rings[:-1]
    return " | ".join(n.text for ring in rings for n in ring)


def _at_prevalence(c: Comparison[Verified], paper: Paper, values: Mapping[str, str]) -> Declaration:
    distinct = printed_values(c, "ppv_npv_prevalence")
    if len(distinct) > 1:
        return stopped(AT_PREVALENCE, "several-prevalences", ", ".join(distinct))
    if not distinct:
        return stopped(AT_PREVALENCE, "other-scale")
    for q in c.ppv_npv_prevalence:
        s = paper.at(q)
        said = _said(q, paper)
        if _PREVALENCES.search(s.text):
            return stopped(AT_PREVALENCE, "several-prevalences", repr(s.text))
        in_row = q.source.kind == "cell" and not q.header
        if (not re.search(r"(?i)\bprevalence", said) or _OBSERVED.search(said)
                or not in_row and not (_PREDICTIVE.search(said) and _COMPUTED_AT.search(said))
                or _OTHERS_STUDY.search(said) and not re.search(r"(?i)\bassum\w+", said)):
            return stopped(AT_PREVALENCE, "no-pattern", repr(s.text))
        if _PER_THOUSAND.search(said) or _OUT_OF.search(flat((q.context or "")[q.end:])):
            return stopped(AT_PREVALENCE, "other-scale", repr(s.text))

    def covers(q: Verified, o: Verified) -> bool:
        same_row = q.source.kind == o.source.kind == "cell" and q.source.table == o.source.table and q.source.row == o.source.row
        return same_row or paper.about(s := paper.at(q), o) or paper.paper_wide(s)

    if not all(any(covers(q, o) for q in c.ppv_npv_prevalence) for o in (*c.ppv, *c.npv)):
        return stopped(AT_PREVALENCE, "stated-elsewhere", repr(c.ppv_npv_prevalence[0].found))
    (value,) = distinct
    if not value.endswith("%"):
        if Reported(value).exact().lo > 1:
            value += "%"
        elif any(not v.endswith("%") and Reported(v).exact().lo > 1 for f, v in values.items() if f not in _SIZES):
            return stopped(AT_PREVALENCE, "other-scale", f"{value} beside percentages")
    return Declared(AT_PREVALENCE, {"ppv_npv_prevalence": value}, {"prevalence of PPV and NPV": tuple(q.source for q in c.ppv_npv_prevalence)})


_SIZES = ("n_pos", "n_neg", "n_total", "tp", "fp", "fn", "tn")


def own_prevalence(c: Comparison[Verified], paper: Paper) -> list[Verified]:
    """The places of `prevalence` that print the sample's own: not one also
    given as PPV's and NPV's, and not one its sentence assumes."""
    theirs = {place(o) for o in c.ppv_npv_prevalence}
    return [o for o in c.prevalence if place(o) not in theirs
            and not _ASSUMED.search(_said(o, paper))]


def prevalence_left_out(c: Comparison[Verified], paper: Paper) -> NotDeclared | None:
    """That a printed prevalence is not given to the check as the sample's
    own (`own_prevalence`), so that its result says so."""
    own = own_prevalence(c, paper)
    left = [o for o in c.prevalence if o not in own]
    return stopped(OWN_PREVALENCE, "prevalence-stated", repr(paper.at(left[0]).text)) if left and not own else None


# --- Averages --------------------------------------------------------------------------------

_AVERAGE = re.compile(r"(?i)\b(?:means?|averag\w+)\b|\bmacro-?averag")
_POOL = re.compile(r"(?i)\b(?:taken|put|grouped|lumped) together\b|\bpool\w*|\bcombin\w+|\baggregat\w+|\bconcatenat\w+|\bsummed\b|\bmicro-?averag\w*|\bmerged\b")
# One reading was settled on; not that readers disagreed, or a guideline.
_AGREED = re.compile(
    r"(?i)\bconsensus\b(?! (?:statement|guideline|criteria|conference|document))|\bmajority\b|\badjudicat\w*|\barbitrat\w*|"
    r"\b(?:disagree\w*|discrepan\w*)\b[^.;]{0,60}\b(?:resol\w+|settl\w+|solved|decid\w+|discuss\w*|third|reconcil\w+)|"
    r"\b(?:resol\w+|settl\w+|solv\w+|decid\w+|reconcil\w+|discuss\w*)\b[^.;]{0,40}\b(?:disagree\w*|discrepan\w*)")
_JOINT = re.compile(r"(?i)\bjoint(?:ly)?\b|\btogether\b")  # weaker: "averaged together" is an average
_READERS = re.compile(
    r"(?i)\b(?:readers?|observers?|raters?|reviewers?|examiners?|assessors?|clinicians?|physicians?|experts?|operators?|"
    r"\w+ologists?|sonographers?|surgeons?|residents|nurses|dentists?|technicians?)\b")
_FOLDS = re.compile(r"(?i)\bfolds?\b|\bcross-?\s?validat\w*|\bleave-one|\bLOOCV\b|\bjack-?knife")
_REPEATS = re.compile(r"(?i)\brepeat\w*|\bruns\b|\btimes\b|\biterations?\b|\bseeds?\b|\brandom splits?\b|\bbootstrap\w*|\bresampl\w*|\bensemble")
_REFERENCE = re.compile(r"(?i)\breference standard|\bgold standard|\bground truth")
# Results of the test; "values" and "results" only where they begin the sentence, not "ADC values".
_VALUES = re.compile(r"(?i)\bsensitivit|\bspecificit|\bmetrics?\b|\bperformance|\baccuracy|^\W*(?:(?:all|the|reported) )*(?:results?|values?|estimates?)\b")
# A label that is only this ("Average", "Mean of readers"), and a header or
# label that averages a metric. Not "Mean platelet volume", an index test.
_AVERAGE_LABEL = re.compile(r"(?i)\W*(?:(?:overall|grand) )?(?:means?|averages?)\b(?: (?:of|over|across|for))?(?: (?:the|all|\w+))?(?: [\w-]+)?\W*")
_AVERAGE_METRIC = re.compile(r"(?i)\b(?:mean|averaged?|median) (?:\w+ )?(?:sensitivit|specificit|accurac|performance|metric)|"
                             r"\b(?:sensitivit|specificit|accurac)\w+(?: |, | ?\()(?:mean|averaged?|median)\b")
# A qualifier "reader" that is more than one: not "Reader 1", "Senior radiologist".
_SEVERAL_READERS = re.compile(
    r"(?i)\b(?:all|both|overall|pooled|total|combined|average|mean|"
    r"(?:readers|observers|raters|reviewers|examiners|assessors|clinicians|physicians|experts|operators|\w+ologists|"
    r"sonographers|surgeons|residents|nurses|dentists|technicians)(?!'))\b")
# Readers who agreed on something other than the readings scored here.
_NOT_THE_READING = re.compile(
    r"(?i)\b(?:other|another|different|additional|further|separate) (?:\w+ )?(?:readers?|observers?|raters?|reviewers?|experts?|"
    r"\w+ologists?|clinicians?|physicians?)\b|\b(?:before|prior to|training|pilot|criteria|meeting|protocol)\b|"
    r"\b(?:segment|annotat|delineat|contour|outlin)\w*")
_SPREAD = re.compile(r"^\s?%?\s?(?:±|\+/-|[(\[]\s?(?:±|SD\b))")


def combined_as(text: str, folds: bool, repeats_or_readers: bool) -> Averaging | Literal["one"] | None:
    """What words say of how values were combined: "one" for one agreed
    reading; None if nothing."""
    agreed, average, pool = (bool(p.search(text)) for p in (_AGREED, _AVERAGE, _POOL))
    if average:
        return "unclear" if pool or agreed else "averaged"
    if agreed:
        return "one"
    if pool:
        return "averaged" if repeats_or_readers else "pooled" if folds else "unclear"
    return "one" if _JOINT.search(text) else None


def _about(metric: str, text: str) -> bool:
    """Whether words are about this metric, or about none by name;
    "accuracy" may stand for all of them, and "mean" is how, not what."""
    return metric in covered(re.sub(r"(?i)\b(?:accurac\w+|means?\b)", "", text))


def _several(text: str) -> bool:
    return bool(_READERS.search(text) or _FOLDS.search(text) or _REPEATS.search(text))


def _at_the_value(o: Verified, metric: str, paper: Paper) -> tuple[Averaging, Pointer] | None:
    """What is printed at one value: a spread after it, a label, a header, a
    sentence or a note that averages it."""
    if _SPREAD.search(flat((o.context or "")[o.end:])):
        return "unclear", o.source
    rings = paper.around(o)
    cell = o.source.kind == "cell"

    def says(n: Near) -> bool:
        if not _about(metric, n.text):
            return False
        return bool(_AVERAGE_METRIC.search(n.text) or _AVERAGE.search(n.text) and _several(n.text)
                    or cell and n.source.kind == "cell" and _is_average_label(n.text))

    for ring in rings if cell else rings[:1]:
        for n in ring:
            if says(n):
                return "averaged", n.source
    return None


def _is_average_label(text: str) -> bool:
    return bool(_AVERAGE_LABEL.fullmatch(text)) and (len(text.split()) == 1 or _several(text))


def averaging(c: Comparison[Verified], metric: str, paper: Paper) -> Declaration | None:
    """`<metric>_averaging`; None if the value is one count, or nothing says
    that it is not."""
    printed: list[Verified] = getattr(c, metric)
    if not printed:
        return None

    def declared(how: Averaging, *places: Pointer) -> Declared:
        return Declared(AVERAGING, {f"{metric}_averaging": how}, {f"{metric} averaging": tuple(dict.fromkeys(places))})

    for o in printed:
        if found := _at_the_value(o, metric, paper):
            return declared(*found)
    for q in (o for q in c.qualifiers if q.kind == "reader" for o in q.value):
        how = combined_as(flat(q.context or q.found), folds=False, repeats_or_readers=True)
        if how in ("averaged", "unclear"):
            return declared(how, q.source)
        if how == "one" or not _SEVERAL_READERS.search(flat(q.found)):
            return None

    def level(s: Sentence) -> int | None:
        """0 at the value (at a place that prints it), 1 for the whole
        paper, None about others."""
        if not _about(metric, s.text) or _REFERENCE.search(s.text):
            return None
        return 0 if any(paper.about(s, o) for o in printed) else 1 if paper.paper_wide(s) else None

    quoted = [(q, s, at) for q in (*c.combined, *c.readers_folds) for s in [paper.at(q)] if (at := level(s)) is not None]
    described = " ".join(flat(q.found) for q in c.readers_folds) + " " + " ".join(s.text for _, s, _ in quoted)
    folds, several = bool(_FOLDS.search(described)), bool(_READERS.search(described) or _REPEATS.search(described))
    for nearest in (0, 1):
        here = [(q, how) for q, s, at in quoted if at == nearest and q in c.combined
                if (how := combined_as(flat(q.found), folds, several)) is not None]
        if here:
            hows = {how for _, how in here}
            if hows == {"one"}:
                return None
            return declared(hows.pop() if len(hows) == 1 else "unclear", *(q.source for q, _ in here))  # type: ignore[arg-type]
    readers = [(q, s) for q, s, _ in quoted if q in c.readers_folds and _several(flat(q.found))]
    # They agreed on one reading, said where they are described.
    if readers and not any(s.source == r.source and combined_as(s.text, False, True) == "one"
                           and not _REFERENCE.search(s.text) and not _NOT_THE_READING.search(s.text)
                           for s in paper.sentences for _, r in readers):
        return declared("unclear", *(q.source for q, _ in readers))
    for s in paper.sentences:  # what the extractor did not quote
        if (_AVERAGE.search(s.text) and _several(s.text) and _VALUES.search(s.text) and level(s) is not None):
            return declared("unclear", s.source)
    return None


def is_averaged(c: Comparison[Verified], metric: str, paper: Paper) -> bool:
    """Whether the metric is averaged over readers or folds, or may be."""
    found = averaging(c, metric, paper)
    return isinstance(found, Declared) and found.inputs[f"{metric}_averaging"] != "pooled"


def one_count_per_patient(c: Comparison[Verified], metric: str, paper: Paper) -> Declaration:
    """`one_result_per_patient` for a CI (interval_rules.py), unless its
    value is averaged, or may be: then it is no binomial count."""
    if is_averaged(c, metric, paper):
        return stopped(ONE_PER_PATIENT, "averaged")
    return one_per_patient(c, metric, paper)
