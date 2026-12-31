"""Hand labels against an extraction: what it got right (issue #51).

Both are paper records (ADR 0008). The extraction's goes through the
provenance check first, as in the pipeline, so what that drops is missing
here. Then, per paper:

- **Items are matched**, never by id, in two steps (`_match`).
  - *By the places they share*: a result of the item's own, printed once at that
    place. The assignment that shares the most is taken, where results count
    before what an item may share with its neighbours (a group's n, a name, a
    df).
  - What is left, *by what the items say* (`_alike`): their names, results
    that agree in the same field, a cell both read. So an item read at other places is found, and
    one that is missing is not replaced by its neighbour.
  - In a table with percentages its groups and its variables are matched each
    on its own.
- **Each labelled value** (a field of an item; each qualifier, each row of a
  variable and each cell of a table of counts is one) is, in the extraction,
  - *correct*: in the same field of the matched item, the same print at the
    labelled place; or at another place only, and agreeing with it (`agree`,
    #63), counted as `place_missed` too;
  - *wrong*: at the labelled place, but as another field or in another item
    (unless the labels say it belongs there too, or that item is not labelled:
    then nobody knows); or the field holds another print, **also beside the
    right one** (a print the labels do not have and that agrees with none of
    them; for a name, one the labels give to another item);
  - *missed*: otherwise. One other print stands for one value: of two rows of
    which one was left out, that one is missed.
- A group's n or a df may belong to several items, so finding it in another
  item of the kind is not wrong, only missed here.
- **Names and quoted words** (a variable's name, a qualifier, "two-sided") are
  the same if one contains the other as whole words, not negated ("Male" is not
  in "Female", nor "disease" in "disease-free"; but "cases" is in "cases and
  controls"). They are reported apart from the
  **numbers** (values and the rows and columns of a table with percentages).
- What the labeller marked "not sure" is left out and counted.
- **Full papers** also show what the extraction has and the labels lack:
  values, and places of a value both have (`PaperScore.extra`).

Accuracy is correct / (correct + wrong), found is (correct + wrong) / all.
Both are **unweighted**: every labelled value counts once, however many items
of its kind the paper has. Not compared: stated percent scales, and which
summaries a test compares; neither is labelled.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from pydantic import ValidationError
from scipy.optimize import linear_sum_assignment

from dtacheck.adapters.jats import Document
from dtacheck.corpus.europepmc import write_atomic
from dtacheck.errors import InputError
from dtacheck.pipeline.mapper import CHECKS
from dtacheck.pipeline.occurrences import where
from dtacheck.pipeline.read import agree, read
from dtacheck.pipeline.runner import takes
from dtacheck.reported import Reported
from dtacheck.schema.provenance import _find, _target, normalise, verify
from dtacheck.schema.record import FIELD_KINDS, SCALE_FIELDS, CellPointer, FrequencyTable, HypothesisTest, PaperRecord, Pointer, Printed, Qualifier
from dtacheck.validation.draw import ITEM_KINDS, ItemKind, LabelDraw
from dtacheck.validation.labels import PREFIX, Labels, load_labels
from dtacheck.validation.page import KINDS

__all__ = ["Extra", "Outcome", "PaperScore", "Tally", "compare", "compare_paper", "practice_report", "tally"]


# --- Values and places ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Line:
    """A row or a column a table with percentages names."""
    table: str
    axis: str
    number: int


@dataclass(frozen=True)
class _Place:
    at: Pointer | _Line
    text: str

    def __str__(self) -> str:
        return f"{self.at.table} {self.text}" if isinstance(self.at, _Line) else f"{self.text!r} at {where(self.at)}"


@dataclass
class _Unit:
    """What is matched: an item, or a group or variable of a table with
    percentages. `values`: each value's field and places; a table of counts
    also has each cell's row and column (`cells`)."""
    name: str  # "s1", "f1.groups[0]"
    kind: ItemKind
    part: str = ""  # "groups", "variables"
    values: list[tuple[str, tuple[_Place, ...]]] = field(default_factory=list)
    cells: dict[_Place, tuple[int, int]] = field(default_factory=dict)

    def add(self, name: str, occurrences: Iterable[Printed]) -> None:
        if places := tuple(_Place(o.source, o.text) for o in occurrences):
            self.values.append((name, places))

    def add_qualifiers(self, qualifiers: Iterable[Qualifier[Printed]]) -> None:
        for q in qualifiers:
            self.add(_QUALIFIER[q.kind], q.value)

    def entries(self, name: str) -> list[tuple[_Place, ...]]:
        """The field's values (several: qualifiers, rows, cells of a table of counts), each with its places."""
        return [places for f, places in self.values if f == name]

    def places(self, name: str) -> list[_Place]:
        return [p for places in self.entries(name) for p in places]


# A group, a reader and "other" are one field: which of them an extractor
# calls it does not matter.
_QUALIFIER = {"cutoff": "cutoff", "subgroup": "group", "reader": "group", "other": "group"}
_LINES = {"count_col": "column", "percentage_col": "column", "rows": "row"}
# The names that say which item it is; the other words say how it was made.
_NAMES = ("index_test", "reference_standard", "variable", "name", "cutoff", "group")
# What several items may share: no sign of which item is meant.
_SHARED = {"n", "n_pos", "n_neg", "n_total", "df", "df1", "df2"}


def _is_number(name: str) -> bool:
    return name in _LINES or name == "counts" or FIELD_KINDS.get(name, "sidedness") != "sidedness"


def _units(record: PaperRecord) -> list[_Unit]:
    out: list[_Unit] = []
    for kind in ITEM_KINDS:
        for item in getattr(record, kind):
            unit = _Unit(item.id, kind)
            out.append(unit)
            if isinstance(item, FrequencyTable):
                unit.add("label", item.label)
                for k, g in enumerate(item.groups):
                    unit = _Unit(f"{item.id}.groups[{k}]", kind, "groups")
                    unit.add("n", g.n)
                    unit.add_qualifiers(g.qualifiers)
                    unit.values += [_line(item.table, f, getattr(g, f)) for f in ("count_col", "percentage_col")]
                    out.append(unit)
                for k, v in enumerate(item.variables):
                    unit = _Unit(f"{item.id}.variables[{k}]", kind, "variables")
                    unit.add("name", v.name)
                    unit.values += [_line(item.table, "rows", r) for r in v.rows]
                    out.append(unit)
                continue
            for name in item.OCCURRENCE_FIELDS:
                if name not in SCALE_FIELDS:
                    unit.add(name, getattr(item, name))
            unit.add_qualifiers(item.qualifiers)
            if isinstance(item, HypothesisTest):
                for i, row in enumerate(item.counts):
                    for j, cell in enumerate(row):
                        unit.add("counts", cell)
                        unit.cells.update({_Place(o.source, o.text): (i, j) for o in cell})
    return out


def _line(table: str, name: str, number: int) -> tuple[str, tuple[_Place, ...]]:
    axis = _LINES[name]
    return name, (_Place(_Line(table, axis, number), f"{axis} {number}"),)


# --- The same print, and agreeing prints -----------------------------------------------------------

def _printed(name: str, text: str) -> str:
    text = normalise(text)
    return re.sub(r"^[pP]?\s*=?\s*", "", text) if FIELD_KINDS.get(name) == "p" else text


def _same(name: str, a: _Place, b: _Place) -> bool:
    """Whether two places are one, with the same print: "p = .03" and ".03"
    are, and of two names one that contains the other."""
    return a.at == b.at and (_printed(name, a.text) == _printed(name, b.text) if _is_number(name) else _contains(a, b))


def _contains(a: _Place, b: _Place) -> bool:
    x, y = (_AFTER_SIGN.sub("", normalise(p.text).casefold()) for p in (a, b))
    return _within(x, y) or _within(y, x)


_AFTER_SIGN = re.compile(r"(?<=[<>=~\u2264\u2265])\s+")  # "≥ 5" is "≥5"
# What right before or after a name makes it another one: "no history of
# disease", "disease-free".
_NEGATED_BEFORE = re.compile(r"\b(?:non|not|no|without|never|ex|former|absence)[\s-]+(?:\w+\s+){0,3}$")
_NEGATED_AFTER = re.compile(r"[\s-]+(?:free|negative)\b")
_MINUS = re.compile(r"(?:^|[^\w-])-$")


@cache
def _within(x: str, y: str) -> bool:
    """Whether the words x stand in y as whole words (or in the plural), not
    negated there; a number, as a whole number with its sign."""
    if not x:
        return False
    before = r"(?<!\w)(?<!\d[.,])" if x[0].isdigit() else r"(?<!\w)" if x[0].isalpha() else ""
    after = r"(?!\w)(?![.,]\d)" if x[-1].isdigit() else r"(?:e?s)?(?!\w)" if x[-1].isalpha() else ""
    return any(not (_NEGATED_BEFORE.search(y[:m.start()]) or _NEGATED_AFTER.match(y, m.end())
                    or x[0].isdigit() and _MINUS.search(y[:m.start()]))
               for m in re.finditer(f"{before}{re.escape(x)}{after}", y))


def _agrees(name: str, a: _Place, b: _Place) -> bool:
    """Whether a value printed at another place agrees: names if one
    contains the other, numbers as the occurrences of a field do (#63). Two
    prints in one cell are not two places."""
    if name in _LINES or a.at == b.at and isinstance(a.at, CellPointer):
        return False
    if not _is_number(name):
        return _contains(a, b)
    kind = "count" if name == "counts" else FIELD_KINDS[name]
    try:
        values = [read(p.text, kind) for p in (a, b)]
        # Of proportions, a bare number above 1 can only be a percentage.
        percent = [kind == "proportion" and not v.endswith("%") and Reported(v).exact().lo > 1 for v in values]
        return agree(values, kind, percent) == "agree"
    except InputError:
        return False


# --- Matching --------------------------------------------------------------------------------------

def _own(u: _Unit) -> list[_Place]:
    """The places that single the unit out: its results; of a group of a
    table its columns and n, of a variable its rows (else all it has)."""
    own = [p for f, places in u.values if _is_number(f) and (f not in _SHARED or u.part == "groups") for p in places]
    return own or [p for _, places in u.values for p in places]


def _match(labels: list[_Unit], pipeline: list[_Unit], document: Document) -> dict[str, _Unit]:
    """Each labelled unit's counterpart, by name; none if it has none."""
    out: dict[str, _Unit] = {}

    @cache
    def once(p: _Place) -> bool:
        return isinstance(p.at, _Line) or _printed_once(p, document)

    for kind, part in {(u.kind, u.part): None for u in labels}:
        ours = [u for u in labels if (u.kind, u.part) == (kind, part)]
        theirs = [u for u in pipeline if (u.kind, u.part) == (kind, part)]

        def assign(score: Callable[[_Unit, _Unit], int], least: int) -> None:
            mine = [u for u in ours if u.name not in out]
            left = [w for w in theirs if all(w is not v for v in out.values())]
            if not mine or not left:
                return
            scores = [[score(a, b) for b in left] for a in mine]
            rows, cols = linear_sum_assignment(scores, maximize=True)
            out.update({mine[i].name: left[j] for i, j in zip(rows, cols) if scores[i][j] >= least})

        assign(lambda a, b: _shared(a, b, once), _RESULT)
        # A name only one item of each side has.
        single = {id(u) for side in (ours, theirs) for u in side if sum(_same_names(u, w) for w in side) == 1}
        assign(lambda a, b: _alike(a, b, id(a) in single and id(b) in single), 1)
    return out


_RESULT = 1000  # a shared result outweighs any number of shared names


def _printed_once(p: _Place, document: Document) -> bool:
    """Whether the print stands only once at its place: else ("p < .001"
    twice in one paragraph) the place does not say which item it is of."""
    assert not isinstance(p.at, _Line)
    rest, n = _target(p.at, document), 0  # a place that does not exist: no match in its reason
    while n < 2 and (found := _find(_printed("p", p.text), rest)):
        rest, n = rest[found[1]:], n + 1
    return n == 1


def _shared(a: _Unit, b: _Unit, once: Callable[[_Place], bool]) -> int:
    """How much two units share: a place is a pointer and its print."""
    theirs = {(p.at, _printed("p", p.text)) for _, places in b.values for p in places}
    own = {p for p in _own(a) if once(p)}
    return sum(_RESULT if p in own else 1 for _, places in a.values for p in places
               if (p.at, _printed("p", p.text)) in theirs)


@dataclass(frozen=True)
class _Names:
    """How the names of two units compare."""
    common: int  # names both have
    differ: bool  # one contradicts
    complete: bool  # neither lacks one the other has (the reference standard aside)


def _names(a: _Unit, b: _Unit) -> _Names:
    common, differ, complete = 0, False, True
    for name in _NAMES:
        fewer, more = sorted((a.entries(name), b.entries(name)), key=len)
        alike = sum(any(_contains(p, q) for p in one for other in more for q in other) for one in fewer)
        common += alike
        differ |= alike < len(fewer)
        complete &= len(fewer) == len(more) or name == "reference_standard"
    return _Names(common, differ, complete)


def _same_names(a: _Unit, b: _Unit) -> bool:
    names = _names(a, b)
    return a is b or names.common > 0 and not names.differ and names.complete


def _alike(a: _Unit, b: _Unit, single: bool) -> int:
    """How much two units say the same that share no place where the print
    stands once; 0 if they are not the same item. They are the same if no name
    contradicts and
    - b read one of a's results' cells, whatever it read there; or
    - more of a's results agree in b than contradict, and a name or a second
      result does too or the print stands at the same place; or
    - they have the same names, only they have them (`single`), and they are
      not in different tables.
    If a name contradicts (it may be another name for the same), three results
    must agree and none contradict."""
    apart = bool((x := _tables(a)) and (y := _tables(b)) and x.isdisjoint(y))
    if a.part and apart:
        return 0
    names = _names(a, b)
    agreed = contradicted = 0
    same_place = False
    own = set(_own(a))
    for name, places in a.values:
        if own.isdisjoint(places) or not (has := b.places(name)):
            continue
        here = any(_same(name, p, q) for p in places for q in has)
        same_place |= here
        if here or any(_agrees(name, p, q) for p in places for q in has):
            agreed += 1
        else:
            contradicted += 1
    theirs = {p.at for p in _own(b)}
    same_cell = any(isinstance(p.at, CellPointer) and p.at in theirs for p in own)
    if names.differ:
        same = agreed >= 3 and not contradicted
    else:
        by_results = agreed > contradicted and (names.common > 0 or agreed > 1 or same_place)
        by_names = single and names.common > 0 and names.complete and not apart
        same = same_cell or by_results or by_names
    # Results count before places, places before names; the 1000 keeps every match above none.
    return 1000 + 10 * (agreed - contradicted) + 5 * same_place + 2 * same_cell + names.common if same else 0


def _tables(u: _Unit) -> set[str]:
    return {p.at.table for p in _own(u) if isinstance(p.at, (CellPointer, _Line))}


# --- One paper --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Outcome:
    """One labelled value: what the extraction made of it. `pipeline`: what
    it has instead, in words."""
    item: str
    kind: ItemKind
    field: str
    result: str  # "correct", "wrong", "missed"
    place_missed: bool
    label: tuple[_Place, ...]
    pipeline: str = ""

    @property
    def number(self) -> bool:
        return _is_number(self.field)


@dataclass(frozen=True)
class Extra:
    """Something the extraction has and the labels lack: a `value` (the
    item, or this field of it, is not labelled) or a `place` of a value both
    have. `item` is the extraction's."""
    item: str
    kind: ItemKind
    field: str
    what: str
    place: _Place


@dataclass(frozen=True)
class PaperScore:
    outcomes: list[Outcome]
    extra: list[Extra]
    places: int  # places labelled, and of those how many the extraction has in the right field
    places_found: int
    not_sure: int
    label_failures: list[str]  # labels not where they point (none, unless the document changed)


def compare_paper(labels: Labels, record: PaperRecord | None, document: Document) -> PaperScore:
    """A paper's labels against its extraction (None: there is none, so
    everything is missed)."""
    ours = _units(labels.record)
    theirs = [] if record is None else _units(_kept(record, document))
    matched = _match(ours, theirs, document)
    of = {id(v): u for u in ours if (v := matched.get(u.name))}  # an extraction's unit -> the labels'
    unsure = {_unsure(n.item, n.field) for n in labels.not_sure}

    def skipped(name: str, f: str) -> bool:
        return (name.split(".")[0], None) in unsure or (name, f) in unsure

    whole = {k for k in ITEM_KINDS if len(labels.drawn[k]) == labels.counts[k] and not any(i[0] == PREFIX[k] for i in labels.unfinished)}

    def known(w: _Unit, f: str) -> bool:
        """Whether the labels say what this field of an extraction's unit should hold."""
        x = of.get(id(w))
        return w.kind in whole if x is None else not skipped(x.name, f)

    outcomes, places, found = [], 0, 0
    for u in ours:
        v = matched.get(u.name)
        shuffled = v is not None and _shuffled(u, v)
        for (name, labelled), o in zip(u.values, _outcomes(u, v, ours, theirs, of, known)):
            if skipped(u.name, name):
                continue
            if shuffled and name == "counts" and o.result == "correct":
                o = replace(o, result="wrong", place_missed=False, pipeline="its table of counts is arranged otherwise")
            outcomes.append(o)
            places += len(labelled)
            found += sum(any(_same(name, p, q) for q in v.places(name)) for p in labelled) if v else 0

    extra = []
    unfinished = {i[0] for i in labels.unfinished}
    for w in theirs:
        if w.name[0] in unfinished:  # it may be one of those
            continue
        u = of.get(id(w))  # type: ignore[assignment]
        for name, extracted in w.values:
            if u is not None and skipped(u.name, name):
                continue
            mine = u.places(name) if u is not None else []
            lacking = [p for p in extracted if not any(_same(name, p, q) for q in mine)]
            if not mine:
                extra.append(Extra(w.name, w.kind, name, "value", extracted[0]))
            else:
                extra += [Extra(w.name, w.kind, name, "place", p) for p in lacking]
    failures = [f"{f.item} {f.field}: {f.text!r}: {f.reason}" for f in verify(labels.record, document).failures]
    return PaperScore(outcomes, extra, places, found, len(labels.not_sure), failures)


def _kept(record: PaperRecord, document: Document) -> PaperRecord:
    """The record without what the provenance check drops."""
    kept = verify(record, document)
    lines = {(f.item, f.field) for f in kept.failures if not f.text}  # rows and columns the table does not have
    tables = []
    for t in kept.frequency_tables:
        if (t.id, "table") in lines:
            continue
        tables.append(t.model_copy(update={
            "groups": [g for k, g in enumerate(t.groups)
                       if not {(t.id, f"groups[{k}].{f}") for f in ("count_col", "percentage_col")} & lines],
            "variables": [v.model_copy(update={"rows": [r for i, r in enumerate(v.rows)
                                                        if (t.id, f"variables[{k}].rows[{i}]") not in lines]})
                          for k, v in enumerate(t.variables)]}))
    return PaperRecord.model_construct(document=record.document, comparisons=kept.comparisons, summaries=kept.summaries,
                                       tests=kept.tests, regressions=kept.regressions, frequency_tables=tables)


def _unsure(item: str, name: str | None) -> tuple[str, str | None]:
    """A "not sure" mark as the unit and field it is about."""
    if name is None:
        return item, None
    part, _, last = name.rpartition(".")
    last = "counts" if last.startswith("counts[") else _QUALIFIER.get(last, last)
    return (f"{item}.{part}" if part else item), last


def _outcomes(u: _Unit, v: _Unit | None, ours: list[_Unit], theirs: list[_Unit], of: Mapping[int, _Unit],
              known: Callable[[_Unit, str], bool]) -> list[Outcome]:
    """What the extraction made of each of a unit's values, in order."""
    # Each value's counterpart: one that has it at its place, else one that
    # no other value has and that agrees.
    found: dict[int, tuple[_Place, ...]] = {}
    agreeing = set()
    spare = {name: v.entries(name) if v else [] for name, _ in u.values}

    def take(name: str, taken: list[tuple[_Place, ...]]) -> None:
        spare[name] = [e for e in spare[name] if all(e is not t for t in taken)]

    for test in (_same, _agrees):
        for k, (name, labelled) in enumerate(u.values):
            if k in found:
                continue
            if hits := [e for e in spare[name] if any(test(name, p, q) for p in labelled for q in e)]:
                # One that holds nothing else, if there is one.
                found[k] = min(hits, key=lambda e: bool(_beside(u, name, labelled, e, ours)))
                if test is _agrees:
                    agreeing.add(k)
                    if _is_number(name):  # one quote may hold two names
                        take(name, [found[k]])
        for name in spare:
            take(name, [found[k] for k, (f, _) in enumerate(u.values) if f == name and k in found])

    out = []
    for k, (name, labelled) in enumerate(u.values):
        result, pipeline = "missed", ""
        if k in found:
            wrong = _beside(u, name, labelled, found[k], ours)
            if not wrong and not _is_number(name) and all(j in found for j, (f, _) in enumerate(u.values) if f == name):
                # A qualifier too many, which is another item's.
                if stray := next((e for e in spare[name] if _beside(u, name, labelled, e, ours)), None):
                    take(name, [stray])
                    wrong = "; ".join(map(str, found[k] + stray))
            result = "wrong" if wrong else "correct"
            pipeline = wrong or ("; ".join(map(str, found[k])) if k in agreeing else "")
        elif pipeline := _elsewhere(u, v, name, labelled, theirs, of, known):
            result = "wrong"
        elif spare[name]:
            result, pipeline = "wrong", "; ".join(map(str, spare[name].pop(0)))
        out.append(Outcome(u.name, u.kind, name, result, result == "correct" and k in agreeing, labelled, pipeline))
    return out


def _beside(u: _Unit, name: str, labelled: tuple[_Place, ...], has: tuple[_Place, ...], ours: list[_Unit]) -> str:
    """What makes a value wrong that holds the right print too, in words;
    empty if nothing does."""
    if _is_number(name):
        wrong = [q for q in has if not any(_same(name, p, q) or _agrees(name, p, q) for p in labelled)]
    else:  # other words may be another name for it, unless the labels give them to another item
        mine = u.places(name)
        wrong = [q for q in has if not any(_contains(p, q) for p in mine)
                 and any(_contains(p, q) for x in ours if x is not u and (x.kind, x.part) == (u.kind, u.part)
                         for p in x.places(name))]
    return "; ".join(map(str, has)) if wrong else ""


def _elsewhere(u: _Unit, v: _Unit | None, name: str, labelled: tuple[_Place, ...], theirs: list[_Unit],
               of: Mapping[int, _Unit], known: Callable[[_Unit, str], bool]) -> str:
    """Where the extraction has a labelled print where it does not belong;
    empty if nowhere, or if the labels do not tell."""
    for w in theirs:
        if w is not v and not _is_number(name):  # a name may stand anywhere
            continue
        for other, places in w.values:
            if (w is v and other == name) or not any(p.at == q.at and _printed(name, p.text) == _printed(name, q.text)
                                                     for p in labelled for q in places):
                continue
            if w is not v and name in _SHARED and (other == name or w.kind != u.kind) or not known(w, other):
                continue
            x = of.get(id(w))
            if x and any(_same(other, q, r) or _agrees(other, q, r) for q in places for r in x.places(other)):
                continue  # the labels have it there too
            return f"{w.name} {other}"
    return ""


def _shuffled(u: _Unit, v: _Unit) -> bool:
    """Whether two tables of counts arrange the same cells differently: a
    table may be turned and its rows and columns reordered, but cells of one
    row must stay in one row (or all in one column), and those of one column
    likewise."""
    pairs = [(u.cells[p], v.cells[q]) for p in u.cells for q in v.cells if _same("counts", p, q)]
    straight = turned = True
    for a, x in pairs:
        for b, y in pairs:
            straight &= (a[0] == b[0]) == (x[0] == y[0]) and (a[1] == b[1]) == (x[1] == y[1])
            turned &= (a[0] == b[0]) == (x[1] == y[1]) and (a[1] == b[1]) == (x[0] == y[0])
    return not (straight or turned)


# --- Counts ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Tally:
    correct: int = 0
    wrong: int = 0
    missed: int = 0
    place_missed: int = 0  # among the correct

    @property
    def accuracy(self) -> float | None:
        judged = self.correct + self.wrong
        return self.correct / judged if judged else None

    @property
    def found(self) -> float | None:
        everything = self.correct + self.wrong + self.missed
        return (self.correct + self.wrong) / everything if everything else None

    def to_json(self) -> dict[str, object]:
        return {"correct": self.correct, "wrong": self.wrong, "missed": self.missed, "place_missed": self.place_missed,
                "accuracy": self.accuracy, "found": self.found}


def tally(outcomes: Iterable[Outcome]) -> Tally:
    outcomes = list(outcomes)
    n = Counter(o.result for o in outcomes)
    return Tally(n["correct"], n["wrong"], n["missed"], sum(o.place_missed for o in outcomes))


# --- Several papers, several models ----------------------------------------------------------------

def _model(papers: Mapping[str, Labels], records: Mapping[str, PaperRecord], documents: Mapping[str, Document]) -> dict[str, object]:
    scores = {p: compare_paper(labels, records.get(p), documents[p]) for p, labels in papers.items()}
    every = [o for s in scores.values() for o in s.outcomes]

    def by_field(chosen: list[Outcome]) -> dict[str, object]:
        return {f: tally(o for o in chosen if o.field == f).to_json() for f in dict.fromkeys(o.field for o in chosen)}

    checks = {}
    for check in CHECKS:
        taken = [o for o in every if takes(check, o.kind, "counts[0][0]" if o.field == "counts" else o.field)
                 or check == "cutoff-table" and o.field == "cutoff"]
        checks[check] = {"all": tally(taken).to_json(), "inputs": by_field(taken)}
    full = {p: s for p, s in scores.items() if papers[p].full}
    extra = [e for s in full.values() for e in s.extra]
    return {
        "overall": tally(every).to_json(),
        "numbers": tally(o for o in every if o.number).to_json(),
        "words": tally(o for o in every if not o.number).to_json(),
        "by_kind": {k: tally(o for o in every if o.kind == k).to_json() for k in ITEM_KINDS},
        "by_field": {k: by_field([o for o in every if o.kind == k]) for k in ITEM_KINDS},
        "by_check": checks,
        "full_papers": {
            "papers": len(full), "places_labelled": sum(s.places for s in full.values()),
            "places_found": sum(s.places_found for s in full.values()),
            **{f"{what}s_not_in_labels": {"numbers": sum(e.what == what and _is_number(e.field) for e in extra),
                                          "words": sum(e.what == what and not _is_number(e.field) for e in extra)}
               for what in ("value", "place")}},
        "no_record": [p for p in papers if p not in records],
        "papers": {p: {
            "not_correct": [{"item": o.item, "field": o.field, "result": o.result, "label": "; ".join(map(str, o.label)),
                             "pipeline": o.pipeline} for o in s.outcomes if o.result != "correct" or o.place_missed],
            **({"not_in_labels": [{"item": e.item, "field": e.field, "what": e.what, "pipeline": str(e.place)} for e in s.extra]}
               if papers[p].full else {})} for p, s in scores.items()},
    }


def _records(directory: Path, papers: Iterable[str]) -> dict[str, PaperRecord]:
    """The directory's paper records of these papers. One that is no paper
    record is as good as none."""
    if not directory.is_dir():
        raise ValueError(f"{directory} is no directory")
    out: dict[str, PaperRecord] = {}
    for path in sorted(directory.glob("*.json")):
        try:
            record = PaperRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except ValidationError:
            continue
        if record.document in out:
            raise ValueError(f"{directory} has two records of {record.document}")
        if record.document in papers:
            out[record.document] = record
    return out


def compare(draw: LabelDraw, folder: Path, document: Callable[[str], Document], models: Mapping[str, Path]) -> str:
    """Score each model's records against the labels in `folder`/labels;
    write comparison.json and comparison.txt there, and return the text."""
    papers: dict[str, Labels] = {}
    for path in sorted((folder / "labels").glob("*.json")):
        labels = load_labels(path, draw)
        if papers.setdefault(labels.record.document, labels) is not labels:
            raise ValueError(f"{path.name}: a second file for {labels.record.document}; keep one")
    if not papers:
        raise ValueError(f"no labels in {folder / 'labels'}")
    documents = {p: document(p) for p in papers}
    records = {name: _records(directory, papers) for name, directory in models.items()}
    out: dict[str, object] = {
        "weighting": "unweighted: every labelled value counts once",
        "seed": draw.seed,
        "labelled": sorted(papers),
        "full": [p for p in sorted(papers) if papers[p].full],
        "not_labelled_yet": [p for p in draw.labelled if p not in papers],
        "unfinished_items": {p: labels.unfinished for p, labels in papers.items() if labels.unfinished},
        "not_sure": sum(len(labels.not_sure) for labels in papers.values()),
        "count_changes": sum(len(labels.count_changes) for labels in papers.values()),
        "label_failures": {p: f for p, labels in papers.items() if (f := compare_paper(labels, None, documents[p]).label_failures)},
        # How many items the labeller counted, and each extraction has.
        "items": {k: {"counted": sum(labels.counts[k] for labels in papers.values()),
                      **{name: sum(len(getattr(r, k)) for r in found.values()) for name, found in records.items()}}
                  for k in ITEM_KINDS},
        "models": {name: _model(papers, found, documents) for name, found in records.items()},
    }
    text = _text(out)
    write_atomic(folder / "comparison.json", (json.dumps(out, indent=2, ensure_ascii=False) + "\n").encode())
    write_atomic(folder / "comparison.txt", (text + "\n").encode())
    return text


def _text(out: dict[str, Any]) -> str:
    models: dict[str, dict[str, Any]] = out["models"]
    lines = [f"{len(out['labelled'])} papers labelled, {len(out['full'])} of them in full; "
             f"{len(out['not_labelled_yet'])} not yet. Unweighted: every labelled value counts once.",
             f"Left out: {out['not_sure']} marks \"not sure\"; "
             f"{sum(len(i) for i in out['unfinished_items'].values())} unfinished items."]
    if out["label_failures"]:
        lines.append(f"LABELS NOT WHERE THEY POINT (has the document changed?): {out['label_failures']}")
    lines += [f"{name}: no paper record for {', '.join(m['no_record'])}; all their values count as missed"
              for name, m in models.items() if m["no_record"]]

    def share(part: int, of: int) -> str:
        return f"{100 * part / of:.1f}% ({part}/{of})" if of else "-"

    def row(name: str, get: Callable[[dict[str, Any]], dict[str, Any] | None]) -> str:
        cells = []
        for m in models.values():
            t: dict[str, Any] = get(m) or Tally().to_json()
            judged = t["correct"] + t["wrong"]
            cells += [share(t["correct"], judged), share(judged, judged + t["missed"]), str(t["place_missed"] or "-")]
        return f"{name:<44}" + "".join(f"{c:<{w}}" for c, w in zip(cells, (20, 20, 14) * len(models)))

    def names(*path: str) -> list[str]:  # what any model has under a key, in order
        found: dict[str, None] = {}
        for m in models.values():
            for key in path:
                m = m[key]
            found.update(dict.fromkeys(m))
        return list(found)

    lines += ["", " " * 44 + "".join(f"{name:<54}" for name in models),
              " " * 44 + f"{'accuracy':<20}{'found':<20}{'place missed':<14}" * len(models)]
    lines += [row(title, lambda m, k=key: m[k]) for title, key in (  # type: ignore[misc]
        ("All values", "overall"), ("  numbers", "numbers"), ("  names and quoted words", "words"))]
    for k in ITEM_KINDS:
        lines += ["", row(k, lambda m: m["by_kind"][k])]
        lines += [row(f"  {f}", lambda m: m["by_field"][k].get(f)) for f in names("by_field", k)]
    lines += ["", "Per check, the inputs it takes from its own items:"]
    for c in CHECKS:
        if any(m["by_check"][c]["inputs"] for m in models.values()):
            lines.append(row(c, lambda m: m["by_check"][c]["all"]))
            lines += [row(f"  {f}", lambda m: m["by_check"][c]["inputs"].get(f)) for f in names("by_check", c, "inputs")]
    lines += ["", "Items: counted by hand, and in each extraction"]
    lines += [f"  {k}: " + ", ".join(f"{who} {n}" for who, n in counts.items()) for k, counts in out["items"].items()]
    for name, m in models.items():
        f = m["full_papers"]
        if f["papers"]:
            v, p = f["values_not_in_labels"], f["places_not_in_labels"]
            lines += ["", f"{name}, {f['papers']} full papers: {share(f['places_found'], f['places_labelled'])} of the labelled places found; "
                      f"not in the labels: {v['numbers']} numbers and {v['words']} names, "
                      f"and other places for {p['numbers']} numbers and {p['words']} names"]
    return "\n".join(line.rstrip() for line in lines)


# --- The practice paper ----------------------------------------------------------------------------

_TITLES = {**{(k.name, name): title for k in KINDS for name, title, _ in k.fields},
           **{("frequency_tables", f): t for f, t in (
               ("n", "Number of people in the group"), ("count_col", "Column with the numbers of people"),
               ("percentage_col", "Column with the percentages"), ("name", "Name of the variable"), ("rows", "Its rows"))}}


def practice_report(answers: Labels, mine: Labels, document: Document) -> str:
    """What a labeller's practice file has otherwise than the answers, in
    plain words."""
    kinds = {k.name: k for k in KINDS}
    counts = [f"{kinds[k].title}: you counted {mine.counts[k]}, the answer is {answers.counts[k]}."
              for k in ITEM_KINDS if mine.counts[k] != answers.counts[k]]
    if counts:
        return "\n".join([*counts, "Correct these counts first: they decide which items are labelled."])

    def said(p: _Place) -> str:
        if isinstance(p.at, _Line):
            return f"{p.at.axis} {p.at.number + 1}"
        if p.at.kind == "text":
            section = document.paragraph(p.at.paragraph).section
            place = "abstract" if any(s.id == section and s.part == "abstract" for s in document.sections) else "text"
        else:
            place = (document.table(p.at.table).label or "table") if p.at.kind != "figure-caption" else "figure"
        return f"{p.text} ({place})"

    def called(name: str, kind: ItemKind, f: str) -> str:
        item, _, part = name.partition(".")
        one = f"{kinds[kind].one[0].upper()}{kinds[kind].one[1:]} {item[1:]}"
        if part:
            one += f", {part.split('[')[0].rstrip('s')} {int(part.split('[')[1][:-1]) + 1}"
        return f"{one}, {_TITLES.get((kind, f), {'cutoff': 'Cutoff', 'group': 'Group of patients'}.get(f, f))}"

    score = compare_paper(answers, mine.record, document)
    lines = []
    for o in score.outcomes:
        what, answer = called(o.item, o.kind, o.field), said(o.label[0])
        if o.result == "missed":
            lines.append(f"{what}: {answer} is not in your file.")
        elif o.result == "wrong":
            lines.append(f"{what}: the answer is {answer}; you have something else, or put it elsewhere.")
        elif o.place_missed:
            lines.append(f"{what}: right, but another place comes first: {answer}.")
    lines += [f"{called(e.item, e.kind, e.field)}: you have {said(e.place)}, the answers have nothing here."
              for e in score.extra if e.what == "value"]
    if mine.unfinished:
        lines.append(f"Not saved yet: {', '.join(mine.unfinished)}.")
    return "\n".join(lines) or "Everything matches the answers."
