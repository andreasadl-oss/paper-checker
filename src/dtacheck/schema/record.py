"""The paper record: the interface between any extractor and the checks
(issue #43; ADR 0002, ADR 0008; docs/paper-record.md).

A paper record is what extraction produces for one paper (GLOSSARY.md): the
values it reports, grouped as the paper groups them into a flat list of
**comparisons**, each with its provenance. A comparison is one index test
against one reference standard, singled out by optional qualifiers (cutoff,
subgroup, reader, other).

Each field holds every place the paper prints its value: a list of
**occurrences** (table cell, body paragraph, table footnote, caption). An
occurrence is a printed string as the paper prints it, with a provenance
pointer into the normalised document (`dtacheck.adapters.jats`). Nothing
is derived or parsed here: a value the paper does not print has no
occurrences (an empty list: absent), and parsing is the mappers' job.

Beside the comparisons, a record lists **summaries** (issue #67): rows of
descriptive statistics (Table 1), one per variable and group, with the
same occurrences and pointers; **hypothesis tests** (issue #68): one
per reported statistical test, its statistic, df, p and stated sidedness,
pointing to the summaries it compares or holding its table of counts; 
**regression rows** (issue #69): one per coefficient of a fitted model,
its coefficient, SE, CI, statistic, df, p and stated sidedness; and
**frequency tables** (issue #49): one per table that prints counts with
percentages, naming its groups' columns and its variables' rows. Code reads
the cells and makes the **frequency rows** from them, one category of one
variable in one group; an extractor never writes those.

The models are generic over the occurrence type, so the record an
extractor returns (`Printed` occurrences) and the record after the
provenance check (`Verified` occurrences, with their spans;
`dtacheck.schema.provenance`) share one shape.
"""

from __future__ import annotations

from typing import Annotated, ClassVar, Generic, Literal, Mapping, Sequence, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = [
    "CI_FIELDS", "COMPARISON_WORD_FIELDS", "COUNT_FIELDS", "FIELDS", "FIELD_KINDS", "ITEM_TYPES", "METRICS", "PROPORTION_FIELDS", "SCALE_FIELDS", "SCHEMA_VERSION",
    "SUMMARY_COUNT_FIELDS", "SUMMARY_FIELDS", "SUMMARY_MEASURE_FIELDS", "SUMMARY_VALUE_FIELDS", "TEST_COUNT_FIELDS",
    "TEST_FIELDS", "TEST_STATISTIC_FIELDS", "TEST_VALUE_FIELDS", "VALUE_FIELDS", "REGRESSION_FIELDS",
    "REGRESSION_MEASURE_FIELDS", "REGRESSION_VALUE_FIELDS", "FREQUENCY_FIELDS", "FREQUENCY_VALUE_FIELDS",
    "CaptionPointer", "CellPointer", "Comparison", "FigureCaptionPointer", "FootnotePointer", "FrequencyGroup", "FrequencyRow",
    "FrequencyTable", "FrequencyVariable", "HypothesisTest", "Item",
    "Kind", "PaperRecord", "Pointer", "Printed", "Qualifier", "RegressionRow", "Summary", "TextPointer", "WORD_FIELDS",
]

SCHEMA_VERSION = 1

# How a value field's printed strings are read (pipeline/read.py): a count,
# a proportion (a DTA metric or CI limit, a frequency row's percentage), a measure (a summary's
# statistic, a test statistic, a regression row's coefficient, SE, CI limit
# or statistic), a p, a sidedness or a df with decimals (mapper.py).
Kind = Literal["count", "proportion", "measure", "p", "sidedness", "df"]

# Named as the checks' inputs (`dtacheck two-by-two --help`).
COUNT_FIELDS = ("n_pos", "n_neg", "n_total", "tp", "fp", "fn", "tn")
METRICS = ("sensitivity", "specificity", "ppv", "npv", "accuracy", "prevalence")
CI_FIELDS = tuple(f"{m}_ci_{side}" for m in METRICS for side in ("lower", "upper"))
# The prevalence PPV and NPV were computed at ("assuming a prevalence of
# 10%", ADR 0018): not the study sample's own, which is `prevalence`.
PROPORTION_FIELDS = METRICS + CI_FIELDS + ("ppv_npv_prevalence",)
VALUE_FIELDS = COUNT_FIELDS + PROPORTION_FIELDS
# Every field of a comparison that lists occurrences, qualifiers and
# stated scales aside.
FIELDS = ("index_test", "reference_standard") + VALUE_FIELDS
# The places that state a proportion field's values are percentages
# (issue #66): `sensitivity_scale` for `sensitivity`, and so on; and
# `label`, a frequency table's places stating "n (%)" (#49).
SCALE_FIELDS = tuple(f"{f}_scale" for f in PROPORTION_FIELDS) + ("label",)

# A comparison's words (ADR 0020): what the paper says about how its values
# were made, quoted. No values: a rule tests the words, or (`design`,
# `accuracy_definition`) they are context for a person.
COMPARISON_WORD_FIELDS = ("ci_method", "ci_level", "analysis_unit", "ppv_npv_source", "readers_folds", "combined",
                          "accuracy_definition", "design")

# A summary's statistics (issue #67), named as the checks' inputs
# (`dtacheck summary-order --help`, `dtacheck sd-range --help`). None of
# them shares a name with a comparison's field.
SUMMARY_COUNT_FIELDS = ("n",)
SUMMARY_MEASURE_FIELDS = ("mean", "sd", "median", "q1", "q3", "minimum", "maximum")
SUMMARY_VALUE_FIELDS = SUMMARY_COUNT_FIELDS + SUMMARY_MEASURE_FIELDS
SUMMARY_FIELDS = ("variable",) + SUMMARY_VALUE_FIELDS

# A hypothesis test's values (issue #68), named as the checks' inputs
# (`dtacheck independent-t --help`, ... `statistic-to-p`): the statistic as
# printed, its degrees of freedom, its p, and the places stating it two-
# or one-sided. `paired` (places stating the test is paired) and `test`
# (places naming it) are no values: the one decides which check a t goes to,
# the other is a rule's (ADR 0020). A table's counts are `counts[i][j]`.
TEST_STATISTIC_FIELDS = ("t", "f", "chi2", "z", "q", "r")
TEST_COUNT_FIELDS = ("df", "df1", "df2")
TEST_VALUE_FIELDS = TEST_STATISTIC_FIELDS + TEST_COUNT_FIELDS + ("p", "sidedness")
TEST_FIELDS = ("variable",) + TEST_VALUE_FIELDS + ("paired", "test")

# Every field that quotes words and is no value.
WORD_FIELDS = COMPARISON_WORD_FIELDS + ("limits", "scoring", "paired", "test")

# A regression row's values (issue #69), named as `regression`'s inputs
# (`dtacheck regression --help`), plus its CI (extracted, not mapped in
# v1): the coefficient (B or an odds ratio, as printed), its SE and CI
# limits and the statistic (t, z, a Wald chi-squared, an F) are measures;
# df a count; p and sidedness as a test's.
REGRESSION_MEASURE_FIELDS = ("coefficient", "se", "ci_lower", "ci_upper", "statistic")
REGRESSION_VALUE_FIELDS = REGRESSION_MEASURE_FIELDS + ("df", "p", "sidedness")
REGRESSION_FIELDS = ("variable",) + REGRESSION_VALUE_FIELDS

# A frequency row's values (issue #49), named as `grim-percentage`'s inputs
# where they are one (`dtacheck grim-percentage --help`): the count and its
# percentage, the group's n, and the denominator printed with the count
# itself ("45/144"). Stated-scale places aside.
FREQUENCY_VALUE_FIELDS = ("count", "percentage", "n", "denominator")
FREQUENCY_FIELDS = ("variable", "category") + FREQUENCY_VALUE_FIELDS


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Pointers --------------------------------------------------------------------------------

class CellPointer(_Model):
    """A table cell by the adapter's slot grid: 0-based, header rows included."""
    kind: Literal["cell"] = "cell"
    table: str
    row: int = Field(ge=0)
    col: int = Field(ge=0)


class TextPointer(_Model):
    """A paragraph of the abstract or the body. The extractor gives no offsets; the provenance check
    finds the span."""
    kind: Literal["text"] = "text"
    paragraph: str


class FootnotePointer(_Model):
    """A table footnote."""
    kind: Literal["footnote"] = "footnote"
    table: str
    footnote: str


class CaptionPointer(_Model):
    """A table's caption (title and caption text, as the adapter gives it)."""
    kind: Literal["caption"] = "caption"
    table: str


class FigureCaptionPointer(_Model):
    """A figure's caption."""
    kind: Literal["figure-caption"] = "figure-caption"
    figure: str


Pointer = Annotated[
    CellPointer | TextPointer | FootnotePointer | CaptionPointer | FigureCaptionPointer,
    Field(discriminator="kind"),
]


# --- Values ----------------------------------------------------------------------------------

class Printed(_Model):
    """One occurrence of a value: the string as printed, and where."""
    text: str = Field(min_length=1)
    source: Pointer


V = TypeVar("V", bound=Printed)


class Qualifier(_Model, Generic[V]):
    """What singles a comparison out within its index test and reference
    standard: a cutoff, a subgroup, a reader, or something else, with every
    place it is printed."""
    kind: Literal["cutoff", "subgroup", "reader", "other"]
    value: list[V] = Field(min_length=1)


class Comparison(_Model, Generic[V]):
    """One index test against one reference standard, under its qualifiers:
    the unit one set of check calls runs on. A paper that splits by cutoff ×
    subgroup has one comparison per cell of the split. Each field lists
    every occurrence of its value; an empty list means absent.

    A print repeated at one pointer within one field or qualifier still
    parses: the provenance check keeps the first and drops the others as
    `duplicate` failures (issue #65), so one sloppy line does not lose the
    paper. Different prints at one pointer (two values in one paragraph)
    are two places. A verified record has distinct places (pointer and
    print) per field (`VerifiedRecord`).

    The word fields quote what the paper says about how the values were made
    (ADR 0020): how the CIs of sensitivity and specificity were computed
    (`ci_method`), at which level (`ci_level`), what was counted
    (`analysis_unit`: patients, lesions, eyes, ...); how PPV and NPV were
    computed (`ppv_npv_source`); the readers, folds or repeats behind the
    values (`readers_folds`) and how they were combined (`combined`); what
    "accuracy" means (`accuracy_definition`); and the study's design
    (`design`). `ppv_npv_prevalence` is a value: the prevalence PPV and NPV
    were computed at, which is not the sample's own (`prevalence`)."""
    # Per-type facts (class constants, not fields): the fields that list
    # occurrences (qualifiers aside), and each value field's kind.
    OCCURRENCE_FIELDS: ClassVar[tuple[str, ...]] = FIELDS + tuple(f"{f}_scale" for f in PROPORTION_FIELDS) + COMPARISON_WORD_FIELDS
    KINDS: ClassVar[Mapping[str, Kind]] = {
        **dict.fromkeys(COUNT_FIELDS, "count"), **dict.fromkeys(PROPORTION_FIELDS, "proportion")}

    id: str = Field(min_length=1)  # unique within the record, e.g. "c1"
    index_test: list[V] = []
    reference_standard: list[V] = []
    qualifiers: list[Qualifier[V]] = []

    n_pos: list[V] = []
    n_neg: list[V] = []
    n_total: list[V] = []
    tp: list[V] = []
    fp: list[V] = []
    fn: list[V] = []
    tn: list[V] = []

    sensitivity: list[V] = []
    sensitivity_ci_lower: list[V] = []
    sensitivity_ci_upper: list[V] = []
    specificity: list[V] = []
    specificity_ci_lower: list[V] = []
    specificity_ci_upper: list[V] = []
    ppv: list[V] = []
    ppv_ci_lower: list[V] = []
    ppv_ci_upper: list[V] = []
    npv: list[V] = []
    npv_ci_lower: list[V] = []
    npv_ci_upper: list[V] = []
    accuracy: list[V] = []
    accuracy_ci_lower: list[V] = []
    accuracy_ci_upper: list[V] = []
    prevalence: list[V] = []
    prevalence_ci_lower: list[V] = []
    prevalence_ci_upper: list[V] = []
    ppv_npv_prevalence: list[V] = []

    # Stated scales (issue #66): every place that states the field's values
    # are percentages (a header "Sensitivity (%)", a caption "values are
    # percentages"), the printed text being the marker ("%", "percentages").
    # Only a percent is stated this way; an empty list states nothing.
    sensitivity_scale: list[V] = []
    sensitivity_ci_lower_scale: list[V] = []
    sensitivity_ci_upper_scale: list[V] = []
    specificity_scale: list[V] = []
    specificity_ci_lower_scale: list[V] = []
    specificity_ci_upper_scale: list[V] = []
    ppv_scale: list[V] = []
    ppv_ci_lower_scale: list[V] = []
    ppv_ci_upper_scale: list[V] = []
    npv_scale: list[V] = []
    npv_ci_lower_scale: list[V] = []
    npv_ci_upper_scale: list[V] = []
    accuracy_scale: list[V] = []
    accuracy_ci_lower_scale: list[V] = []
    accuracy_ci_upper_scale: list[V] = []
    prevalence_scale: list[V] = []
    prevalence_ci_lower_scale: list[V] = []
    prevalence_ci_upper_scale: list[V] = []
    ppv_npv_prevalence_scale: list[V] = []

    ci_method: list[V] = []
    ci_level: list[V] = []
    analysis_unit: list[V] = []
    ppv_npv_source: list[V] = []
    readers_folds: list[V] = []
    combined: list[V] = []
    accuracy_definition: list[V] = []
    design: list[V] = []

    def scales(self) -> dict[str, list[V]]:
        """The places stating a percent scale, per proportion field that has
        any (keyed by the value field: "sensitivity", not
        "sensitivity_scale")."""
        return {name: occ for name in PROPORTION_FIELDS if (occ := getattr(self, f"{name}_scale"))}

    def values(self) -> dict[str, list[V]]:
        """The occurrences of each field present (qualifiers, stated
        scales and word fields aside), in field order."""
        return {name: occ for name in FIELDS if (occ := getattr(self, name))}


class Summary(_Model, Generic[V]):
    """One row of descriptive statistics (a Table 1 row, issue #67): one
    variable in one group, singled out by qualifiers (a subgroup such as
    "Cases"; none: the whole sample), with every place each statistic is
    printed. The unit `summary-order` and `sd-range` calls run on. Like a
    comparison's, each field lists occurrences; an empty list is absent.
    A range "23.0–45.0" gives a minimum and a maximum, an IQR "28.0–40.0" a
    q1 and a q3; an IQR printed as one width has no field.

    `limits` lists the places stating which values the variable can have: a
    scale's possible range ("ranges from 0 to 20") or an eligibility limit
    ("aged 18 or older"); `scoring` those stating how many items a score has
    and how each is scored ("10 items, each scored 0-3"); both in the words
    printed (issue #49). No values: a rule tests the words
    (pipeline/summary_rules.py)."""
    OCCURRENCE_FIELDS: ClassVar[tuple[str, ...]] = SUMMARY_FIELDS + ("limits", "scoring")
    KINDS: ClassVar[Mapping[str, Kind]] = {
        **dict.fromkeys(SUMMARY_COUNT_FIELDS, "count"), **dict.fromkeys(SUMMARY_MEASURE_FIELDS, "measure")}

    id: str = Field(min_length=1)  # unique within the record, with the comparisons' ids, e.g. "s1"
    variable: list[V] = []
    qualifiers: list[Qualifier[V]] = []

    n: list[V] = []
    mean: list[V] = []
    sd: list[V] = []
    median: list[V] = []
    q1: list[V] = []
    q3: list[V] = []
    minimum: list[V] = []
    maximum: list[V] = []
    limits: list[V] = []
    scoring: list[V] = []

    def scales(self) -> dict[str, list[V]]:
        """No scale is stated for a summary's statistics: always empty (the
        same interface as a comparison's, for the mapper)."""
        return {}

    def values(self) -> dict[str, list[V]]:
        """The occurrences of each field present (qualifiers, `limits`
        and `scoring` aside), in field order."""
        return {name: occ for name in SUMMARY_FIELDS if (occ := getattr(self, name))}


class HypothesisTest(_Model, Generic[V]):
    """One reported statistical test (issue #68; a hypothesis test, not the
    index test): the unit `independent-t`, `paired-t`, `one-way-anova`,
    `f-to-p`, `chi-squared`, `z-or-q` and `statistic-to-p` calls run on.

    Its statistic is in the field named as the check input it is printed
    as (`t`, `f`, `chi2`, `z`, `q`, `r`), with its degrees of freedom (`df`;
    `df1` and `df2` for F) and `p` as printed ("p = .032", "< .001").
    `sidedness` lists the places stating the test two- or one-sided ("All
    tests were two-sided"): a fact with provenance, never guessed; none
    means the checks' default. `paired` lists the places stating it is
    paired ("paired t test"), `test` those naming the test behind the p
    ("chi-squared test"; ADR 0020). `groups` names the summaries (#67) whose
    mean, SD and n it compares, in the order printed (group 1 first): a
    link inside the record, not a printed value. `counts` is its table of
    counts, rows of cells, each cell a list of occurrences (an empty cell:
    not printed)."""
    # The cells of the table of counts (`counts[i][j]`) are counts too.
    OCCURRENCE_FIELDS: ClassVar[tuple[str, ...]] = TEST_FIELDS
    KINDS: ClassVar[Mapping[str, Kind]] = {
        **dict.fromkeys(TEST_STATISTIC_FIELDS, "measure"), **dict.fromkeys(TEST_COUNT_FIELDS, "count"),
        "p": "p", "sidedness": "sidedness"}

    id: str = Field(min_length=1)  # unique within the record, with the comparisons' and summaries' ids, e.g. "h1"
    variable: list[V] = []
    qualifiers: list[Qualifier[V]] = []
    groups: list[str] = []

    t: list[V] = []
    f: list[V] = []
    chi2: list[V] = []
    z: list[V] = []
    q: list[V] = []
    r: list[V] = []
    df: list[V] = []
    df1: list[V] = []
    df2: list[V] = []
    p: list[V] = []
    sidedness: list[V] = []
    paired: list[V] = []
    test: list[V] = []
    counts: list[list[list[V]]] = []

    def scales(self) -> dict[str, list[V]]:
        """No scale is stated for a test's values: always empty."""
        return {}

    def cells(self) -> dict[str, list[V]]:
        """Each cell of the table of counts by its name, `counts[i][j]`,
        empty ones included."""
        return {f"counts[{i}][{j}]": cell for i, row in enumerate(self.counts) for j, cell in enumerate(row)}

    def values(self) -> dict[str, list[V]]:
        """The occurrences of each field present (qualifiers, `paired`
        and `test` aside), in field order, then the cells of the table of counts."""
        fields = {name: occ for name in ("variable",) + TEST_VALUE_FIELDS if (occ := getattr(self, name))}
        return {**fields, **{name: occ for name, occ in self.cells().items() if occ}}


class RegressionRow(_Model, Generic[V]):
    """One coefficient of a fitted model as printed (issue #69; a row of a
    regression table, or the same values in the text): the unit
    `regression` calls run on.

    Fields are named as the check's inputs: `coefficient` is what the
    coefficient column prints (B, or an odds ratio where B would be: the
    check tries both readings, so none is judged here), `se` its standard
    error, `statistic` the test statistic as printed (t, z, a Wald
    chi-squared, an F: the check reads it as |t| and as t²), `df` the
    residual degrees of freedom, `p` as printed. `ci_lower` and `ci_upper`
    are the coefficient's CI limits: extracted with provenance, not mapped
    in v1 (odds-ratio-ci needs the CI declared Wald, a rule: #49).
    `sidedness` lists the places stating the test two- or one-sided, as a
    hypothesis test's."""
    OCCURRENCE_FIELDS: ClassVar[tuple[str, ...]] = REGRESSION_FIELDS
    KINDS: ClassVar[Mapping[str, Kind]] = {
        **dict.fromkeys(REGRESSION_MEASURE_FIELDS, "measure"), "df": "count", "p": "p", "sidedness": "sidedness"}

    id: str = Field(min_length=1)  # unique within the record, with every other list's ids, e.g. "b1"
    variable: list[V] = []
    qualifiers: list[Qualifier[V]] = []

    coefficient: list[V] = []
    se: list[V] = []
    ci_lower: list[V] = []
    ci_upper: list[V] = []
    statistic: list[V] = []
    df: list[V] = []
    p: list[V] = []
    sidedness: list[V] = []

    def scales(self) -> dict[str, list[V]]:
        """No scale is stated for a regression row's values: always empty."""
        return {}

    def values(self) -> dict[str, list[V]]:
        """The occurrences of each field present (qualifiers aside), in
        field order."""
        return {name: occ for name in REGRESSION_FIELDS if (occ := getattr(self, name))}


class FrequencyGroup(_Model, Generic[V]):
    """One group of a frequency table: its qualifiers, as a summary's (none:
    the whole sample), the places of its n, and its columns, counted from 0
    as a cell pointer's. A cell "45 (30.0)" prints both, so its two columns
    are the same."""
    qualifiers: list[Qualifier[V]] = []
    n: list[V] = []
    count_col: int = Field(ge=0)
    percentage_col: int = Field(ge=0)


class FrequencyVariable(_Model, Generic[V]):
    """One variable of a frequency table: the places of its name ("Sex"), and
    the row of each of its categories ("Women", "Men"), or the one row of a
    yes/no variable ("Diabetes", "Male, n (%)")."""
    name: list[V] = []
    rows: list[Annotated[int, Field(ge=0)]] = []


class FrequencyTable(_Model, Generic[V]):
    """One table that prints counts with their percentages (issue #49), as an
    extractor returns it: where things are, no cell's value. `label` lists
    the places stating the format, in the words printed ("n (%)"). The
    provenance check reads the cells and makes the frequency rows of them
    (`dtacheck.schema.provenance`)."""
    id: str = Field(min_length=1)  # unique within the record, with every other list's ids, e.g. "f1"
    table: str
    label: list[V] = []
    groups: list[FrequencyGroup[V]] = []
    variables: list[FrequencyVariable[V]] = []


class FrequencyRow(_Model, Generic[V]):
    """One category of one variable in one group, printed as a count with
    its percentage (issue #49; "Women | 45 (30.0)"): the unit
    `grim-percentage` calls run on. Made by code from a frequency table, and
    no part of what an extractor returns.

    `variable` is what the categories split ("Sex"), `category` the one
    counted ("Women"; empty for a yes/no variable such as "Diabetes"), the
    group a qualifier as a summary's (none: the whole sample). `count` and
    `percentage` are the printed pair, `n` the size of the group (from the
    column header "Cases (n = 150)"), `denominator` a denominator printed
    with the count itself ("144" in "45/144 (31.2)"). `percentage_scale`
    lists the frequency table's `label` places over the cell ("n (%)"):
    the fact a rule tests (pipeline/rules.py), and the percentage's stated
    scale (#66).

    Rows are linked by where they are printed: rows in one table column are
    one group, rows in one table row one category across groups. The
    categories of a variable share `of`, the variable's place in the record."""
    OCCURRENCE_FIELDS: ClassVar[tuple[str, ...]] = FREQUENCY_FIELDS + ("percentage_scale",)
    KINDS: ClassVar[Mapping[str, Kind]] = {
        "count": "count", "percentage": "proportion", "n": "count", "denominator": "count"}

    id: str = Field(min_length=1)  # its table's id and its count's cell, "f1[2,1]"
    of: str = ""  # its variable, "f1.variables[0]"
    variable: list[V] = []
    category: list[V] = []
    qualifiers: list[Qualifier[V]] = []

    count: list[V] = []
    percentage: list[V] = []
    n: list[V] = []
    denominator: list[V] = []
    percentage_scale: list[V] = []

    def scales(self) -> dict[str, list[V]]:
        """The places stating the percentage's scale ("n (%)")."""
        return {"percentage": self.percentage_scale} if self.percentage_scale else {}

    def values(self) -> dict[str, list[V]]:
        """The occurrences of each field present (qualifiers and stated
        scales aside), in field order."""
        return {name: occ for name in FREQUENCY_FIELDS if (occ := getattr(self, name))}


# An item (GLOSSARY.md): any one entry of a paper record's lists. A new
# list type is added here, with its OCCURRENCE_FIELDS and KINDS.
Item = Comparison | Summary | HypothesisTest | RegressionRow | FrequencyRow
ITEM_TYPES: tuple[type[Item], ...] = (Comparison, Summary, HypothesisTest, RegressionRow, FrequencyRow)


def _field_kinds() -> dict[str, Kind]:
    kinds: dict[str, Kind] = {}
    for t in ITEM_TYPES:
        for name, kind in t.KINDS.items():
            if kinds.setdefault(name, kind) != kind:
                raise TypeError(f"field {name!r} has two kinds: {kinds[name]} and {kind}")
    return kinds


# Every value field of every item type, by name, with its kind (a name
# shared by two types, such as `p`, has one kind).
FIELD_KINDS: Mapping[str, Kind] = _field_kinds()


def _unique_ids(groups: Sequence[Item | FrequencyTable]) -> None:
    ids = [c.id for c in groups]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(f"comparison, summary, test, regression row and frequency table ids must be unique: {', '.join(dupes)}")


class PaperRecord(_Model):
    """What an extractor returns for one paper."""
    schema_version: Literal[1] = 1  # SCHEMA_VERSION
    document: str  # the normalised document's id (Document.id)
    comparisons: list[Comparison[Printed]]
    summaries: list[Summary[Printed]] = []  # Table 1 rows (issue #67)
    tests: list[HypothesisTest[Printed]] = []  # hypothesis tests (issue #68)
    regressions: list[RegressionRow[Printed]] = []  # regression rows (issue #69)
    frequency_tables: list[FrequencyTable[Printed]] = []  # counts with percentages, per table (issue #49)

    @model_validator(mode="after")
    def _ids(self) -> PaperRecord:
        _unique_ids([*self.comparisons, *self.summaries, *self.tests, *self.regressions, *self.frequency_tables])
        return self
