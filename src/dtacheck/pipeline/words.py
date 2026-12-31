"""The paper's words as the rules on comparisons and tests read them
(ADR 0020): its sentences, what is printed around a value, nearest first,
and whether an extractor's quote is of the words a pattern found.

Matched on text of the same length as the document's (`flat`: every dash a
"-", every space a " "), so offsets stay the document's.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from typing import Iterable, Iterator, Sequence

from dtacheck.pipeline.occurrences import covers
from dtacheck.schema.provenance import Passage, Verified, VerifiedRecord
from dtacheck.schema.record import CellPointer, Pointer

__all__ = ["ANOVA_NAME", "CORRECTIONS", "METHODS_SECTION", "POST_HOC", "RESAMPLED", "T_NAME", "UNEQUAL_VARIANCES", "SENTENCE_END", "UNIT", "Near", "Paper", "Sentence", "flat", "quotes"]

SENTENCE_END = re.compile(
    r"(?<!\bvs)(?<!\be\.g)(?<!\bi\.e)(?<!\bapprox)(?<!\bal)(?<!\b[Ff]ig)(?<!\bNo)[.!?]\s+(?=[^a-z\s])")

# What a patient can have several of, without the plural's "s" or "es".
UNIT = (r"lesion|nodule|eye|sample|specimen|image|scan|segment|episode|visit|joint|vessel|isolate|swab|tumou?r|mass|polyp|"
        r"examination|procedure|cyst|plaque|stone|fracture|node|tooth|teeth|knee|hip|breast|kidney")
# More of them, that in the singular often name a place or a disease ("Lung disease").
UNIT_PLURAL_ONLY = r"shoulder|elbow|wrist|ankle|aneurysm|stenose|ovarie|lung|ulcer|wound|gland"

# Names and signs of tests that several rules look for: parts of patterns that ignore case.
T_NAME = r"\bt[- ]?tests?\b|\bstudent(?!i)"
ANOVA_NAME = r"\b(?:RM|r)?ANOVAs?\b|\banalys[ie]s of variance|\bF[- ]tests?\b"
UNEQUAL_VARIANCES = (
    r"\bwelch|\bsatterthwaite|\b(?:unequal|different|separate)[- ](?:\w+ )?varianc|\bheterosc?k?edastic|\bheterogen(?:e?ous|eity (?:of|in)) (?:the )?(?:\w+ )?varianc|"
    r"\bvariances (?:[\w-]+ ){0,6}?(?:unequal|differ\w*|heterogen\w+|violat\w+|not (?:be )?(?:\w+ )?(?:equal|the same|homogen\w+|assumed|met|similar|satisfied|given))\b|"
    r"\bhomo(?:geneity of (?:the )?(?:\w+ )?varianc\w*|scedasticity) (?:[\w-]+ ){0,4}?(?:violat\w+|rejected|not)\b|"
    r"\b(?:not|without) (?:be |the )?assum\w+ (?:that |of )?(?:the )?(?:equal|homogen\w+) (?:of )?varianc")
POST_HOC = r"\btukey|\bstudenti[sz]ed range|\bscheff|\bdunn|\bgames[- ]howell|\bnewman[- ]keuls|\bduncan'?s|\bLSD\b|\bpost[- ]?hoc"
RESAMPLED = r"\bbootstrap|\bpermutation|\brandomi[sz]ation|\bbayes|\bweighted|\brobust|\btrimmed|\byuen"
CORRECTIONS = (  # of p for several tests, by name
    r"\bbonferroni|\bholm\b|\bhochberg|\bhommel|\bbenjamini|\byekutieli|\bFDR\b|\bfalse[- ]discovery|\b(?:sidak|šidák)|"
    r"\b(?:family|experiment)-?\s?wise|\bFWER?\b|\bstep-?\s?(?:down|up) (?:\w+ )?(?:procedure|method|correction|adjust)|\bclosed test|\bgate-?keeping|"
    r"\bhierarchical test")

_FLAT = {**dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212\ufe63\uff0d"), "-"), ord("\u00b7"): ".",
         ord("\u2019"): "'", **dict.fromkeys(map(ord, "\u00a0\u2009\u202f\u2002\u2003"), " ")}

# The titles of sections whose statements are about the whole paper.
METHODS_SECTION = re.compile(r"(?i)\b(?:methods?|methodology|statistic\w*|analys[ie]s|procedures?)\b")
_OTHER_SECTION = re.compile(r"(?i)\b(?:results?|findings|discussion|introduction|background|conclusions?|limitations?)\b")


def flat(text: str) -> str:
    return text.translate(_FLAT)


@dataclass(frozen=True)
class Sentence:
    """One sentence of a place (a table cell is one), `flat`, with where it
    starts in the place's text."""

    text: str
    start: int
    passage: Passage

    @property
    def source(self) -> Pointer:
        return self.passage.source


@dataclass(frozen=True)
class Near:
    """A text printed around a value, `flat`, and its place."""

    text: str
    source: Pointer


def _sentences(p: Passage) -> Iterator[Sentence]:
    text = flat(p.found)
    ends = [m.end() for m in SENTENCE_END.finditer(text)] if p.source.kind != "cell" else []
    for a, b in zip([0, *ends], [*ends, len(text)]):
        yield Sentence(text[a:b], a, p)


def _stands_at(s: Sentence, o: Verified) -> bool:
    """Whether a sentence is of an occurrence's place. A pointer may name a
    merged cell by any of its slots; a sentence's names the first."""
    a, b = s.source, o.source
    return a == b or (a.kind == b.kind == "cell" and a.table == b.table and o.slots is not None and (a.row, a.col) == o.slots[:2])


def quotes(o: Verified, s: Sentence, start: int, end: int) -> bool:
    """Whether a quote takes in some of what a pattern found at [start,
    end) of a sentence."""
    return _stands_at(s, o) and o.start < s.start + end and s.start + start < o.end


class Paper:
    """A verified record's paper: every sentence, and what is printed around
    a value."""

    def __init__(self, record: VerifiedRecord) -> None:
        self._said = record.said

    @cached_property
    def sentences(self) -> list[Sentence]:
        return [s for p in self._said for s in _sentences(p)]

    def find(self, pattern: re.Pattern[str]) -> Iterator[tuple[Sentence, re.Match[str]]]:
        """Every match of a pattern in the paper, by sentence."""
        for s in self.sentences:
            for m in pattern.finditer(s.text):
                yield s, m

    def around(self, o: Verified) -> list[list[Near]]:
        """What is printed around a value, nearest first. For one in a text:
        its sentence, then its paragraph. For one in a table cell: the
        cell, its row's labels, each heading above its row from the last up,
        its column headers, the table's caption and its footnotes, but for
        those only other cells cite."""
        if not isinstance(o.source, CellPointer):
            own = [s for s in self.sentences if s.source == o.source]
            sentence = [s.text for s in own if s.start <= o.start < s.start + len(s.text)]
            return [[Near(t, o.source) for t in sentence], [Near(s.text, o.source) for s in own]]
        table = o.source.table
        cell = [Near(flat(o.context or ""), o.source)]
        if o.around is None:
            return [cell]

        def at(texts: Iterable[str]) -> list[Near]:
            return [Near(flat(t), next((p.source for p in self._said if p.found == t and getattr(p.source, "table", None) == table),
                                       CellPointer(table=table, row=0, col=0))) for t in texts]

        a = o.around
        notes = [n for n in at(a.notes) if not (n.source.kind == "footnote" and n.source.footnote in a.footnotes_elsewhere)]
        return [cell, at(a.row_labels), *(at([t]) for _, t in reversed(a.headings)), at(a.column_headers), notes]

    def at(self, q: Verified) -> Sentence:
        """The sentence a quote starts in. A cell that prints no letter
        ("10%") is not among the paper's sentences: then its own text."""
        found = (s for s in self.sentences if _stands_at(s, q) and s.start <= q.start < s.start + len(s.text))
        return next(found, None) or Sentence(flat(q.context or q.found), 0, Passage(**dict(q), sections=()))

    def about(self, s: Sentence, o: Verified) -> bool:
        """Whether a sentence stands at a value: in its paragraph, in its
        table's caption, in a footnote it or no cell cites, or in its cell,
        a header or label over it or a heading above its row."""
        if s.source.kind == "footnote" and o.around and s.source.footnote in o.around.footnotes_elsewhere:
            return False
        if (s.source.kind == o.source.kind == "cell" and s.source.table == o.source.table and o.around
                and any(row == s.source.row for row, _ in o.around.headings)):
            return True
        return _stands_at(s, o) or covers(s.passage, o.source)

    def paper_wide(self, s: Sentence) -> bool:
        """Whether a sentence is about the whole paper: a paragraph under a
        methods or statistics title."""
        titles: Sequence[str] = s.passage.sections
        return (s.source.kind == "text" and any(METHODS_SECTION.search(t) for t in titles)
                and not any(_OTHER_SECTION.search(t) for t in titles))
