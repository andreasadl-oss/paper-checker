# The paper record

Issue #43, spec #54 (Pipeline v1). The **paper record** is what extraction
produces for one paper (GLOSSARY.md): the values it reports, grouped as the
paper groups them, each with its provenance. It is the interface between
any extractor and the checks (ADR 0002, ADR 0008). An extractor (an LLM, a
person, a later rule-based reader) fills it. The **provenance check** then
keeps only the occurrences printed where their pointer says, and mappers
(#46) turn what is left into check inputs. What checks are run on is
derived from it by code, never chosen by the LLM.

Code: `src/dtacheck/schema/record.py` (the models, pydantic v2) and
`src/dtacheck/schema/provenance.py` (`normalise`, `verify`). Tests:
`tests/test_paper_record.py`, `tests/test_provenance.py`. Examples:
`tests/fixtures/records/`. All of them are invented (ADR 0010).

## Shape

A paper record is a flat list of **comparisons**. A comparison is one
index test against one reference standard, singled out by optional
**qualifiers** (`cutoff`, `subgroup`, `reader`, `other`); a split by
cutoff × subgroup gives one comparison per cell of the split. There is no
separate population field: a subgroup qualifier, or `other`, says which
patients a comparison is about (e.g. "patients with a valid index test
result"); without one it is the whole study.

Each field lists **every place in the abstract and the body where its value
is printed**: table cell, body text, table footnote, caption. Each such **occurrence** is
the text as the paper prints it at that place, plus a pointer to the
place, and is checked on its own. An empty list means the value is absent
(not printed). Occurrences in one field are distinct places: a place is a
pointer and the print there, so two different prints in one paragraph
("86% … (87%)") are two places. The same print repeated at one pointer in
one field or qualifier still parses, and the provenance check keeps the
first and drops each later one as a `duplicate` failure (#65). One place may serve several fields (both CI limits in one cell).

```
PaperRecord
  schema_version: 1
  document: str                    # Document.id of the normalised document
  comparisons: [Comparison]
  summaries: [Summary]             # Table 1 rows (#67); ids unique with the comparisons'
  tests: [HypothesisTest]          # reported statistical tests (#68); ids unique with both
  regressions: [RegressionRow]     # coefficients of fitted models (#69); ids unique with all three
  frequency_tables: [FrequencyTable]  # counts with their percentages (#49); ids unique with all four

Comparison
  id: str                          # unique in the record
  index_test, reference_standard: [Printed]
  qualifiers: [{kind: cutoff | subgroup | reader | other, value: [Printed]}]   # value: at least one
  n_pos, n_neg, n_total, tp, fp, fn, tn: [Printed]
  sensitivity, specificity, ppv, npv, accuracy, prevalence: [Printed]
  <metric>_ci_lower, <metric>_ci_upper: [Printed]   # CI, each limit apart
  ppv_npv_prevalence: [Printed]    # the prevalence PPV and NPV were computed at; not the sample's own
  ci_method, ci_level, analysis_unit, ppv_npv_source, readers_folds, combined,
  accuracy_definition, design: [Printed]   # word fields: how the values were made (ADR 0020)
  <field>_scale: [Printed]   # per proportion field: places stating its values are percentages (#66)

Summary
  id: str                          # unique in the record, e.g. "s1"
  variable: [Printed]
  qualifiers: [{kind, value: [Printed]}]   # the group, e.g. subgroup "Cases"; none: the whole sample
  n: [Printed]                     # a count
  mean, sd, median, q1, q3, minimum, maximum: [Printed]   # measures
  limits: [Printed]                # places stating its possible range or an eligibility limit (#49)
  scoring: [Printed]               # places stating its items and how each is scored (#49)

HypothesisTest
  id: str                          # unique in the record, e.g. "h1"
  variable: [Printed]
  qualifiers: [{kind, value: [Printed]}]
  groups: [str]                    # ids of the summaries compared, group 1 first (a link, not printed)
  t, f, chi2, z, q, r: [Printed]   # the statistic, in the field of what it is printed as
  df, df1, df2: [Printed]          # counts; df1 and df2 for an F
  p: [Printed]                     # as printed: "p = .032", "< .001", "n.s."
  sidedness: [Printed]             # places stating it two- or one-sided
  paired: [Printed]                # places stating it paired
  counts: [[[Printed]]]            # a table of counts: rows of cells, each cell its occurrences

RegressionRow
  id: str                          # unique in the record, e.g. "b1"
  variable: [Printed]              # the predictor
  qualifiers: [{kind, value: [Printed]}]   # e.g. other "Model 2"
  coefficient, se: [Printed]       # B, or an odds ratio where B would be; its SE (measures)
  ci_lower, ci_upper: [Printed]    # the CI printed in the row (measures; not mapped in v1)
  statistic: [Printed]             # as printed: t, z, Wald, F (a measure)
  df: [Printed]                    # the residual df (a count)
  p, sidedness: [Printed]          # as a test's

FrequencyTable
  id: str                          # unique in the record, e.g. "f1"
  table: str                       # the table's id
  label: [Printed]                 # places stating the format, as printed: "n (%)"
  groups: [{qualifiers: [{kind, value: [Printed]}],   # as a summary's; none: the whole sample
            n: [Printed],                             # the size of the group
            count_col: int, percentage_col: int}]     # the same column for "45 (30.0)"
  variables: [{name: [Printed], rows: [int]}]         # "Sex" and the rows of its categories; no cell's value

Printed = {text: str, source: Pointer}             # one occurrence
Pointer = {kind: "cell", table, row, col}          # the adapter's slot grid, from 0, header rows included
        | {kind: "text", paragraph}                # a body paragraph; the check finds the span
        | {kind: "footnote", table, footnote}      # a table footnote
        | {kind: "caption", table}                 # a table's caption (Table.caption)
        | {kind: "figure-caption", figure}         # a figure's caption (Figure.caption)
```

The value names are the check inputs' (`dtacheck two-by-two --help`,
`dtacheck sens-spec-ci --help`). A paper record serialises to and from
JSON. Hand labels (#51, `docs/labelling-codebook.md`) are paper records too,
so that they and an extraction compare place by place. A labeller gives one
place per value, and every place only in the full papers.

An invented example (`tests/fixtures/records/table_and_text.json`,
shortened): a sensitivity printed both in Table 1 of
`tests/fixtures/jats/table_and_text.xml` (`0.85`, CI `0.70 to 0.94`) and in
the text:

> Test Y had a sensitivity of 0·85 (95% CI 0·70–0·94) and a specificity of
> 0·91 (0·84–0·96); see Table 1.

```json
{
  "schema_version": 1,
  "document": "PMC0000045",
  "comparisons": [{
    "id": "c1",
    "index_test": [
      {"text": "test Y", "source": {"kind": "text", "paragraph": "m1"}},
      {"text": "Test Y", "source": {"kind": "text", "paragraph": "r1"}},
      {"text": "test Y", "source": {"kind": "caption", "table": "t1"}}
    ],
    "reference_standard": [
      {"text": "biopsy", "source": {"kind": "text", "paragraph": "m1"}},
      {"text": "biopsy", "source": {"kind": "caption", "table": "t1"}}
    ],
    "sensitivity": [
      {"text": "0.85", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 1}},
      {"text": "0·85", "source": {"kind": "text", "paragraph": "r1"}}
    ],
    "sensitivity_ci_lower": [
      {"text": "0.70", "source": {"kind": "cell", "table": "t1", "row": 1, "col": 2}},
      {"text": "0·70", "source": {"kind": "text", "paragraph": "r1"}}
    ]
  }]
}
```

The other examples: a single 2×2 table with its counts repeated in the
text (`single_2x2.json`), a table split by cutoff (`cutoffs.json`, one
comparison per cutoff), a cutoff × subgroup split (`cutoff_subgroup.json`,
one comparison per cell of the split, each with two qualifiers) and one
reader's values printed only in the text (`text_only.json`).

## The provenance check

`verify(record, document) -> VerifiedRecord`. For each occurrence:

1. Resolve the pointer. A table, row, column, paragraph, footnote or
   figure that does not exist is `no-such-target`. The abstract is read like
   the body, and an occurrence there is marked (`abstract`; #56, below). A
   table outside any section (`floats-group`, `back`) counts as body, and so
   does a figure caption (the adapter gives figures no section). A cell pointer into a table printed only as an image
   (`Table.kind == "image"`) is `image-table`: it has no cells to read.
   Its caption and footnotes are text and are read as usual.
2. **Normalise** the printed string and the target text the same way:
   whitespace runs (including no-break, thin and narrow spaces) to one
   space, and whitespace right before `%` removed (`87 %` reads `87%`);
   the minus-sign variants U+2212, U+2012, U+FE63, U+FF0D and the en dash
   U+2013 to `-`; a middle dot `·`, and a comma between two digits, to
   `.`.
3. Find the first occurrence that is a **token**: not preceded by a digit
   or a decimal mark; not followed by a digit, or by a decimal mark and a
   digit; and not preceded by a minus sign that the printed value leaves
   out. Nor may a value up to 1 leave out a `%` right after it: `0.7` copied
   from `0.7%` would be read as 70%. A quote of words (`ci_method`, `test`, `limits`, ...) may differ in
   capitals from the print ("assuming" for "Assuming"). So `87` matches in `87%` and `87 (80–92)`, not in `187`, `87.5` or
   `0.87`.
4. Found: the occurrence is kept as a `Verified` value, with `start`, `end`
   (into the text of the cell, paragraph, footnote or caption as the
   document has it) and `found`, exactly the characters there. Not found:
   `absent`.

An occurrence that fails is an **extraction failure**: it is dropped and
recorded (`Failure`: item id (GLOSSARY.md), field, printed text, pointer, reason),
and the field keeps its other occurrences. A field whose occurrences all
fail is absent. Nothing is repaired or searched for elsewhere. A qualifier
none of whose occurrences passes is dropped from its item, and
`VerifiedRecord.lost_qualifiers` names the item. `VerifiedRecord.failure_counts()` gives the
failures in the paper per reason (`absent`, `no-such-target`,
`image-table`, `duplicate`, `not-a-scale` (#66)), for the denominators beside the inventory (#47).

`VerifiedRecord.values()` gives the verified occurrences per comparison
and field. The mappers (#46) read values from it, and whether a value's
occurrences agree with each other is decided there (#63, below; it needs
number reading, so it is not part of this check).

### The abstract beside the body (#56)

Decided 2026-12-23 (`src/dtacheck/pipeline/abstract.py`; it replaces the
rule that only the body is read):

- **The body goes first.** The checks use the body's value, and the
  abstract's only where the body prints none. A value printed in both
  counts once: the body's places alone decide the value used, the variants
  and the experimental agreement diagnostic. A name and a qualifier likewise.
- **Abstract and body disagree.** Each value printed in both is compared
  (`agree`): "87%" in the abstract and "86.7%" in the body agree, "88%" and
  "86.7%" do not. A disagreement is listed per paper and counted in the
  corpus summary (`abstract_and_body`), apart from the results: never a tier
  or a flag, and no variant group.
- **Counts are not mixed.** A count in the abstract is used only if the body
  prints no count for that item. "75 patients were enrolled" beside 30 + 40
  analysed in a table is no error, but 30 + 40 ≠ 75 would be flagged as one.
- **Places that state a fact** for a rule or a test (`limits`, `scoring`,
  `paired`) are read in both. `sidedness` goes by the body first, since two
  places that differ would make variants. A table in the abstract never
  declares a frequency row.

### The stated scale (#66)

A paper often states the scale once, not on each value: a column header
"Sensitivity (%)", a row header "Prevalence, %", a caption "Values are
percentages". Guessing the scale from the values ignores what the paper
says, and cannot tell a small percentage printed without a sign (a
prevalence "0.8" meaning 0.8%) from a proportion, so the statement is
extracted as a fact of its own.

- **Shape: one list per proportion field, `<field>_scale`**
  (`sensitivity_scale`, `sensitivity_ci_lower_scale`, ...; none for
  counts). Each entry is an ordinary occurrence: the marker as printed
  (`%` from "Sensitivity (%)", `percentages` from the caption) and a
  pointer to the header cell, caption, footnote or paragraph. The same
  shape as every other field keeps the record flat, gives the provenance
  check and its failures nothing new to learn ("sensitivity_scale",
  `absent`), and lets the mapper read a field's scale by name. A caption
  that covers several fields is listed under each. One per field, not
  per metric: a CI printed on another scale than its estimate must not
  inherit the estimate's "%".
- **Only a percent is stated.** An empty list states nothing; a
  proportion is never stated by absence, so the guess still decides then.
- **Provenance**: checked like any occurrence, and the text must state a
  percent: `percent` in any case, or a `%` not right after a digit (the
  `%` of "95% CI" is a value's sign, and the token rule already refuses
  it). A scale found where it points but stating no percent (text
  "Sensitivity") is dropped as `not-a-scale`.
- **Coverage** (decided 2026-12-20): a stated scale in a header cell
  (in `<thead>` or a `<th>`) covers a value cell only if that header is
  above it in the same column (on the slot grid, spans included:
  "Accuracy (%)" spanning two sub-columns covers both). One in a row
  label covers the cells to its right in its row ("Prevalence, %" covers
  its row); a row label is a body cell in the table's leading label
  columns: column 0, and each next column whose body cells print no digit
  ("Site | Measure | …": both). A "%" in any other cell (a body cell
  "n (%)" above a value) covers nothing else. A table's caption or footnote covers
  all its cells. One in a paragraph or figure caption covers occurrences
  at that same place. It never reaches the text: "0.86" in a paragraph is
  not a percentage because a table header says "%". So a "%" from an
  "n (%)" column never turns the sensitivity "0.86" beside it into 0.86%.
  The provenance check keeps the slots a cell covers (`slots`) and
  whether it is a header or a row label (`header`, `row_label`), so the
  mapper needs no document for this.
- **Not covering**: a verified stated scale that covers none of its
  field's values is not applied (each value falls back to its sign, then
  the guess). It is listed per paper (`scale_not_covering`) and counted in
  the summary as `scale-not-covering`, never as an extraction failure: it
  is where it points, only not over the value.
- **Beside the value** (decided 2026-12-23): if a verified stated percent
  for the field stands in the same table row as a value it does not cover
  (its column prints a digit, "CA 19-9", so it is no label column), and the
  value has no `%` of its own and no other scale covers it, the unit is an
  input error about the scale: "0.86" beside "Sensitivity, %" may be 86% or
  0.86%. A "%" elsewhere in the table still leaves the value to the guess.
- **Order per value** (the mapper): (1) a `%` sign on the value; (2) a
  verified stated scale that covers it, written onto the value as the
  sign a check reads ("86" -> "86%"); (3) the old guess, the call's one
  `percent` switch, from the values left: all above 1, percentages; all at
  most 1, proportions; a mix, an input error. Since only a percent is
  stated, a sign never contradicts a stated scale.
- **Contradiction** (decided 2026-12-23, replacing the rule of
  2026-12-20 that fired only against another occurrence): a value covered
  by a stated percent, printed without its own `%` and at most 1 (1 itself: decided 2026-12-31), is an
  input error (marked as about the scale), never resolved, alone or
  beside other places: it could be a proportion or a small percentage.
  "0.86" under "Sensitivity (%)" and "0.8" under "Prevalence (%)" are
  both input errors, and so is "1.00"; "86" under it is 86%; "0.86%" with
  its own sign is 0.86%. The trade-off: a true small percentage printed
  bare under a "%" header ("0.8" meaning 0.8%) is not checked, rather
  than a proportion printed there by mistake giving a false flag. A
  frequency row's printed count can settle it (#49, below).
- **Agreement and precision** use each occurrence's decided scale, so a
  scale stated in a header makes bare values decidable: "86" under "%"
  and "0.86" in the text agree.
- **Counted**: each call names, per proportion value, where its scale came
  from (`scales`: sign, stated, guess) and lists the stated scales it used
  among its sources (`sensitivity_scale: t1[0,5]`). The corpus summary
  counts, per check, the values of every call made by source, the units
  not mapped for an input error about the scale (`scale.input_errors`: a
  contradiction, or a percent beside the value, as above, or a guess that cannot read the values), and
  the stated scales not covering.

### Summaries (#67)

A **summary row** (`Summary` in code; "summary" for short below) is one
row of descriptive statistics, as a participant
characteristics table (Table 1) prints them: one variable in one group.
The group is a qualifier (usually `subgroup`, the column header "Cases
(n = 20)"); several qualifiers for nested headers; none for the whole
sample. Its statistics are named as the inputs of `summary-order` and
`sd-range`: `n` (the size of the group the statistics describe, often
printed only in the column header), `mean`, `sd`, `median`, `q1`, `q3`,
`minimum`, `maximum`. A range "23.0–45.0" gives a minimum and a maximum;
an IQR printed as its limits "28.0–40.0" a q1 and a q3; an IQR printed as
one number (its width) is no quartile and has no field.

Example: `tests/fixtures/records/table1.json`, pointing into
`tests/fixtures/jats/table1.xml` (invented).

- **Separate from comparisons**: a Table 1 row is about participants, not
  about an index test against a reference standard, so it has its own
  list and its own unit. Test statistics and regression rows (#68, #69)
  follow the same pattern: a list per kind of row, fields named as their
  checks' inputs, the same occurrences.
- **Provenance**: checked exactly as a comparison's; a failure's
  `item` is the summary's id.
- **Reading** (read.py, kind `measure`): a middle dot is a decimal point;
  a comma is a thousands separator if the value also has a decimal point
  or two or more commas (`1,234.5`, `1,234,567`), else a decimal comma
  (`12,5`), except a lone comma followed by exactly three digits
  (`1,234`), which could be either: an input error, never a guess. A
  measure is read on the scale printed: no stated scale, no guess, and
  values with and without `%` are undecidable. `n` is a count.
- **Agreement and variants** as for comparisons: "34" in the text and
  "34.0" in Table 1 agree, and the call uses 34.0; an SD printed "6.5"
  and "6.6" differs, and the sd-range call becomes a variant group.
- **Units** (the mapper): `summary-order` when any of minimum, q1,
  median, q3, maximum is extracted (with fewer than two the check returns
  NOT_CHECKABLE: nothing was tested); `sd-range` when the SD is extracted
  with a minimum or a maximum, not mapped (`missing-input`) unless sd,
  minimum, maximum and n are all there; the mean is passed when printed.
  `sd-or-se` when a mean and an SD are extracted, on a stated range only
  (next point).
- **Stated limits** (#49, rule 3 `stated-limits`;
  `src/dtacheck/pipeline/summary_rules.py` lists every condition).
  `limits` holds the places that state which values the variable can have,
  in the words printed: "ranges from 0 to 20", "aged 18 or older". No value
  is extracted: code tests the words, checks that the same variable is
  named there and in the row, and reads the numbers. Scales by a possible
  range; age, in years, by an eligibility limit; limits on other variables
  ("BMI > 30") are not read. An upper age limit of 75 becomes the bound 76,
  since it includes someone aged 75.8. `sd-or-se` needs both ends and an SD
  labelled as one where it is printed, else it is `not-declared`.
  `summary-order` takes either end; without a limit it runs as before, so
  its declaration source goes per call (*rule* with a limit, else *none*).
- **Stated scoring** (#49, rule 4 `integer-items`, same file). `scoring`
  holds the places that say how many items a score has and how each is
  scored: "10 items, each scored 0-3". On the same tests of words and
  variable, a mean gets a `grim` call, and with an SD labelled as one a
  `grimmer` call; otherwise they are `not-declared`. n must be printed in
  the value's cell or its own table row: a header's n may count
  participants without a score. The score is a sum (`items` = 1) only if
  the words say so; otherwise `items` is the number stated, the finer grid.
- **Counted** per summary in the corpus summary (`papers`, `summaries`,
  `calls`), and in the inventory as `summary_order`, `sd_range` and
  `mean_sd` (with the statement `scale_range` or `eligibility_limits`: the inputs of `sd-or-se`;
  with `integer_scoring`: those of `grim` and `grimmer`). For the pilot the
  corpus summary also counts the rows whose mean GRIM could fail at the
  printed decimals and n (`checks.grim.mean_could_fail`, ADR 0012),
  whatever is stated: 3.51 with n = 28 counts, 3.5 with n = 28 does not.

### How a comparison's values were made (#75, #77, #83)

**Word fields** quote the few words that say it, at every place, under each
comparison they cover ("Wilson score method" in the statistics section belongs
to all). They are no values: they are left out of `values()`, of agreement
between occurrences and of variant groups. The rules of ADR 0020 test them:

| Field | Says | Rule and what it declares |
|---|---|---|
| `ci_method` | how the CIs of sensitivity and specificity were computed | `ci-method`: `method` |
| `ci_level` | their level | `ci-level`: `level_95` (the default) |
| `analysis_unit` | what was counted: patients, lesions, eyes | `one-per-patient`: `one_result_per_patient` (the default) |
| `ppv_npv_source` | how PPV and NPV were computed | `ppv-npv-from-sample` |
| `ppv_npv_prevalence` (a value) | the prevalence they were computed at | `ppv-npv-prevalence` |
| `readers_folds`, `combined` | several readers, folds or repeats, and how they became one value | `averaging`: `<metric>_averaging` |
| `accuracy_definition` | what "accuracy" means | none: listed among the call's sources |
| `design` | how participants were recruited | none: context |

A paper that prints PPV or NPV at several prevalences has one comparison per
prevalence, with the prevalence as a qualifier of kind `other`.

The verified record also keeps the paper's text (`said`: each paragraph, caption,
footnote and cell, with its sections' titles), since a word that stops a rule may
stand far from the value.

### Hypothesis tests (#68)

A **hypothesis test** is one statistical test whose result the paper
prints (not the index test): "t(58) = 0.49, p = 0.311", "F(2, 57) =
0.3716", "χ² test, p = 0.02", a DeLong "Z = 1.80". Example:
`tests/fixtures/records/tests.json`, pointing into
`tests/fixtures/jats/tests.xml` (invented, on the book's examples).

- **Its own list, the summaries reused**: a test is neither a DTA result
  nor a Table 1 row. The means, SDs and ns a t-test or one-way ANOVA
  recomputes from are a Table 1's rows, so the test names those
  **summaries** by id (`groups`, group 1 first) instead of copying them:
  each value is extracted once, with its places, and its agreement and
  failures are counted once. A group that names no summary does not
  reject the record (a sloppy id would lose the paper); its units are an
  input error.
- **Fields named as the checks' inputs**: the statistic sits in the field
  of what it is printed as (`t`, `f`, `chi2`, `z`, `q`, `r`), so no "kind
  of test" is judged; `df` (`df1`, `df2` for F) are counts (a Welch df
  "57.35" is an input error: the checks take whole df); `p` is read as
  `ReportedP` reads it, and occurrences agree if their claims overlap
  ("< .05" and "= .032"; the narrower is used). A table of counts is
  `counts`, rows of cells, each cell a list of occurrences, named
  `counts[i][j]` in failures and sources; a cell whose occurrences all fail
  is left empty, so the table keeps its shape.
- **Sidedness is an extracted fact**, not a declaration: every place that
  states the test two- or one-sided ("All tests were two-sided" is listed
  under each test it covers), checked like a value, read to `two-sided`
  or `one-sided` (a text stating neither or both is an input error).
  Nothing stated: nothing passed, the checks' default (two-sided, and
  one-sided in the data's direction with a note). Places that disagree
  are a variant group like any field. No direction (`greater`, `less`)
  is read in v1: it is relative to the check's group order, which a rule
  would have to establish.
- **Paired** is a fact the same way: a place stating the test paired. It
  decides between independent-t and paired-t, and keeps an F from being
  read as a one-way ANOVA and a table of counts as a chi-squared test
  (McNemar's is not computed); it is listed among the call's sources.
- **The test's name** is a word field (`test`, #84), asked for every test. The
  rule `named-test` reads it for a table of counts, and `ordinary-p` for a p
  beside a t, F, χ², r, Z or Q (#78, ADR 0021), and `group-test` for a t or F beside
  its groups (#79, ADR 0022).
- **The df says which test a t or F with groups comes from** (#79, ADR 0022), so the
  group checks get it as printed, decimals and all ("57.4", "57,4"). f-to-p,
  z-or-q and statistic-to-p take whole numbers only: there a decimal is an input error.
  Without a df neither the t or F nor its p is tested.
- **Log values:** if the paper speaks of log-transformed values or geometric means
  anywhere, the group checks do not run (`not-declared`, rule `log-transformed`, with
  the words).
- **Units** (the mapper, `_test_units`): independent-t (a t with two
  groups) or paired-t (the same, stated paired; n is the n both summaries
  print); one-way-anova (an F with two or more groups, not paired);
  chi-squared (a table of counts, not paired); f-to-p (an F; needs df1 and df2);
  z-or-q (a Z; a Q, which needs df); statistic-to-p (a t, chi2 or r;
  needs df), one unit per statistic, but none for a chi2 whose whole table goes
  to chi-squared (#78). A t or F with groups gives both its
  group check and its p check: one recomputes the statistic from the
  summaries, the other p from the statistic, and both are counted per
  check. A p with groups but no printed statistic gives no group unit: it
  may come from another test (Mann-Whitney). Missing a required input
  (a group's mean, SD or n, a count, a df) is `missing-input`. A count a
  paper does not print (the complement "n - 12" of a "12 (60%)") is not
  derived, so chi-squared needs every cell printed.
- **Counted** per test in the corpus summary (`papers`, `tests`,
  `calls`), and in the inventory as one quantity per check
  (`independent_t`, `paired_t`, `one_way_anova`, `chi_squared`, `f_to_p`,
  `z_or_q`, `statistic_to_p`). Declaration source *none or
  rule*: chi-squared (`test`), f-to-p, z-or-q and statistic-to-p (`ordinary_p`),
  independent-t, paired-t and one-way-anova (both).

### Regression rows (#69)

A **regression row** is one coefficient of a fitted model as the paper
prints it: a row of a regression table ("Age | 0.52 | 0.21 | 2.48 |
.015"), or the same values in the text ("B = 0.693 (SE 0.250, Wald =
7.684, p = .006)"). Example: `tests/fixtures/records/regression.json`,
pointing into `tests/fixtures/jats/regression.xml` (invented; the book's
§4.2.6 gives the formula only, so the rows are the hand-worked ones of
`tests/test_regression.py`).

- **Its own list, not more fields on a test**: a regression row's values
  are all inputs of one check, `regression`, which tries every reading
  itself (the coefficient as B or an odds ratio, with the SE of ln OR or
  the delta-method SE; the statistic as |t| or t², so a Wald χ² or an
  F(1, df) is fine; p from z or t). So the statistic is one field,
  `statistic`, whatever it is called where printed (the rule `statistic-name`
  reads that from the paper, #80), and no "kind of
  statistic" or "kind of coefficient" is judged in extraction. On a
  hypothesis test, the statistic sits in the field of what it is printed
  as, and that field decides the checks: a regression row's t with its
  df would also give a `statistic-to-p` call (p from t a second time,
  without the coefficient and SE), and the coefficient, SE and CI would
  be fields no test check takes. Separate lists keep each unit's counts to its own check.
- **Fields named as the check's inputs** (`dtacheck regression
  --help`): `coefficient`, `se`, `statistic` (measures, read as printed:
  a percent is the check's input error), `df` (the residual df, a count;
  a fractional df is an input error), `p` and `sidedness` read as a
  test's (#68). One coefficient per row: where B is printed beside an
  odds ratio (SPSS's B and Exp(B)) or a standardised beta, B, whose SE
  is printed.
- **The CI** (`ci_lower`, `ci_upper`) is extracted with provenance and
  counted in the agreement diagnostic, but not mapped in v1: the check
  that takes it, `odds-ratio-ci`, runs only on a CI declared Wald, a
  rule (#49). The CI printed in the row may be of the odds ratio while
  the coefficient is B (SPSS's "95% CI for Exp(B)"); a rule that maps it
  must tell them apart.
- **Units** (the mapper): one `regression` call per row that prints any
  of the coefficient, SE, statistic or p; one alone is called, and the
  check says nothing could be tested (NOT_CHECKABLE), as for
  summary-order. A df or sidedness alone is no unit. The check needs no
  particular input (it decides what can be tested), so there is no
  `missing-input`; not mapped is `input-error` or `occurrences-differ`.
- **Counted** per row in the corpus summary (`papers`, `regressions`,
  `calls`), and in the inventory as `regression`. An extraction failure
  counts for a check only if it is in the list the check's unit lives in
  (a regression row's `p` for `regression`, a test's for the test
  checks). Declaration source *none or rule*: `statistic_name`, from the words
  before the statistic or its column header, and `ordinary_p` (ADR 0023,
  `pipeline/regression_rules.py`).

### Frequency tables and rows (#49)

A **frequency table** is one table that prints counts of participants with
their percentages, usually Table 1. The extractor says where things are: the
columns of each group, the rows of each variable, and the places that say
"n (%)". It copies no cell. Code reads the cells and makes the **frequency
rows**: one category of one variable in one group, "Women | 45 (30.0)" under
"Cases (n = 150), n (%)". Example: `tests/fixtures/records/frequencies.json`,
pointing into `tests/fixtures/jats/frequencies.xml` (invented, on the
examples agreed on #49).

- **One entry per table**, not one per cell: listing every cell costs about
  15 times the output and is too much to label by hand. Counts and
  percentages in running text are not extracted.
- **Reading the cells** (`provenance.py`, after the places are checked): a
  row is a count with its percentage, "45 (30.0)", "45/144 (31.2%)" or
  "45, 30.0%". The percentage comes first only if the label says "% (n)". If the
  two stand in separate columns, code joins them. Each value read keeps its
  place, as an extracted one does.
- **A cell that prints no such pair** ("-", "12.3 (4.5)", "28.6%" alone, a
  cell merged over two groups) makes no row. It is listed per paper
  (`cells_without_pair`) and counted in the corpus summary; it is no
  extraction failure.
- **Extraction failures**: a place where the text is not printed, as for
  every field (`groups[0].n`); a row or column the table does not have
  (`no-such-target`), and one named twice (`duplicate`). If a column does
  not exist, the table gives no rows: a total over its groups would be
  wrong.
- **A row's id** is its table's id and its count's cell: `f1[2,1]`. Its
  category is its row's label, read by code; a yes/no variable ("Diabetes",
  "Male, n (%)") has none.
- **"n (%)" is the percentage's stated scale** (`label`; a row's
  `percentage_scale`), quoted in full: the same places say both that the
  values are percentages (#66) and that they are counts with percentages,
  which the rule tests. A heading above the row that prints its variable
  ("Sex, n (%)" above "Women" and "Men") covers it too. For separate columns
  a header "%" over the one and "n" (or "No.", "Number", ...) over the other
  says the same.
- **A bare percentage below 1** (signed off 2026-12-23) is read as a
  percentage when only that is possible with the printed count: "1 (0.7)"
  with n = 150 is 0.7%, since 1/150 = 0.67% and no 1/d is 0.7. The
  denominators are rule 1's: any number from the count up to n, a row total,
  the whole sample. "2 (0.1)" (2/20 = 0.1) stays an input error, as for every
  other stated percent. "0 (0.0)" is 0 on either scale, so it is read, and
  such a category counts when a variable's categories are added up (rule 2).
  "2 (1)" of 150 is 1%, since a proportion of 1 is everyone.
- **What the table says around a cell**: a verified occurrence keeps the
  whole text it was found in (`context`), and one in a body cell its column
  headers, row labels, the headings above, the table's caption and
  footnotes and the footnotes cited (`around`). Read by code from the
  document, so a rule sees a word that stops it whether or not the
  extractor copied it. Not stored with an inventory's places.
- **Units** (the mapper): one `grim-percentage` unit per frequency row.
  Rules 1 and 2 (`n-percent`,
  `n-percent-complete`; `src/dtacheck/pipeline/rules.py`, which lists every
  condition and blocker) declare it `binary_data` and choose the
  denominators accepted; otherwise it is `not-declared`, with the blocker.
  Declaration source *rule*: each result names the rule and its places
  (`declaration`).
- **Counted** per row in the corpus summary (`papers`, `frequencies`,
  `calls`), with the results per rule (`rules`) and the units not declared
  per blocker (`not_declared_by`), and in the inventory as
  `counts_with_percentages`.

### Decimal marks and thousands in the checks

The paper record keeps every string as printed; this check only
normalises for matching. Turning a printed string into a number is the
mapper's job (#46), by field type:

- `·` (middle dot) is always a decimal point;
- in proportion, percentage and CI fields, a comma is a decimal point;
- in count fields, a comma followed by exactly three digits is a thousands
  separator, and any other comma is an input error.

The mapper does this in `src/dtacheck/pipeline/read.py` (`read`), then
normalises as above.

**Agreement** (#63, `agree`). Each occurrence stands for the true values
that round to it (`Reported.conventional()`), on one scale: a value with
`%`, or covered by a stated scale (#66, above), is a percentage; values
with neither are percentages if all are above 1, proportions if all are
at most 1, and the scale is *undecidable* if they mix (the mapper's
per-call rule). Counts are whole numbers. A
field's occurrences **agree** if their intervals share more than one
point: `86%`, `86.0%`, `0.86` and `0.861` all agree; `86%` and `87%`
([85.5, 86.5] and [86.5, 87.5]) only touch at an exact half and
*disagree*, since agreement merges occurrences and skips the variant rule
below; counts `40` and `41` disagree, `1,234` and `1234` agree. When they
agree the call uses one value, the most precise (most decimals on one
scale; ties: the first in a table cell, else the first printed), and the
field names every place. When they disagree or the scale is undecidable,
the field *differs* (decided 2026-12-20):

- **one field** of a call differs: the call becomes a **variant group**,
  one call per distinct value of that field, everything else the same.
  Every variant is run. If all give the same tier, the group gives one
  result with that tier (the table cell's variant, else the first),
  carrying every variant's result and a marker that the occurrences
  differed. If the tiers differ, or a variant is an input error, the
  group gives no result: **depends on occurrence**, with every variant
  kept for review, never a flag and never counted in a tier;
- **two or more fields** differ: the call is not made, "occurrences
  differ", so the number of combinations stays small.

Both are mapping outcomes, counted in the corpus summary, not tiers or
notes (ADR 0013).

**The agreement diagnostic** (experimental, #63,
`src/dtacheck/pipeline/agreement.py`). Per paper: the fields printed two
or more times, of those how many agree, disagree or are undecidable (an
occurrence that cannot be read as its field's kind counts as
undecidable), and each disagreement with its item, field and
occurrences (printed text and place). Written in the per-paper JSON under
`data/private/` as `occurrence_agreement` and counted in the corpus
summary, both marked experimental. It is never a tier, a flag or a note
(ADR 0003, ADR 0013), and the first assumption on a disagreement is an
extraction error: only after a person has checked it can it count as an
inconsistency in the paper.

Thousands separators are not normalised here: a printed `1234` fails
against a cell's `1,234` (copy as printed), while `1,234` matches itself.

### The en dash

The en dash is normalised to `-`, like the minus signs. Papers use it both
as a minus sign (`–0.5`) and in ranges (`82–90`), and both stay right:

- `–0.5` in a cell matches a printed `−0.5`, `-0.5` or `–0.5`, so an
  extractor that writes a proper minus sign is not failed for the
  typesetter's choice. A printed `0.5` does not match: the token rule
  refuses a match right after a minus sign the printed value leaves out.
- In `82–90`, `82`, `90` and `82–90` all match. A printed `-90` does not:
  a `-` right after a digit joins a range, so it is not read as a minus
  sign. In `0.2–0.5`, `0.5` matches and `-0.5` does not.

Not normalising it would fail every negative value printed with an en dash
that an extractor writes with a minus sign, and would still need the range
rule for the hyphen-minus (`0.2-0.5`). The cost of normalising: the dash
alone cannot tell a range from a minus sign, so the rule reads a dash right
after a digit as a range. A negative upper limit printed with only one
dash (`0.2–0.5` meaning 0.2 to −0.5) would be misread, but such a range
cannot be read either way without a second dash (`−1.2–−0.5`, which reads
correctly).

## Decisions (signed off 2026-12-20)

1. **Comparison, flat list**: one comparison per index test × reference
   standard × qualifiers; nesting order differs between papers, and flat
   keeps each comparison self-contained.
2. **Fields named as the check inputs, each CI limit its own field**: a
   pointer can say where each limit is printed, and failures read directly
   ("sensitivity_ci_lower").
3. **Only what is printed, as strings**: a derived value has no printed
   source to check, and arithmetic is not the LLM's job (ADR 0002).
4. **Every place a value is printed, as a list**: each occurrence is
   checked on its own and a bad one costs only itself; the occurrences
   can later be checked against each other (a separate ticket).
5. **Pointers: cell, text (no offsets), footnote, caption, figure
   caption**: the LLM spike (#40) found model character offsets wrong
   about 70% of the time, and captions often name the index test or
   cutoff.
6. **Token match in exactly the target, else an extraction failure**:
   never repaired (spec #54), so a value cannot pass from the wrong place.
7. **Whitespace before `%` removed when normalising**: `87 %` and `87%`
   are the same printed value.
8. **Thousands separators not normalised**: copy as printed; a printed
   `1234` against `1,234` stays a failure.
9. **No separate population field in v1**: subgroup and other qualifiers
   cover it.
10. **Tables printed only as images fail as `image-table`**: the
    inventory tells them apart from pointer errors (`no-such-target`).
11. **Comma and middle-dot decimals converted by the mapper (#46), by
    field type** (above): only the field type tells a decimal comma from
    a thousands separator.
12. **pydantic v2, generic over the occurrence type; en dash read as
    `-`**: every library compared in #40 takes pydantic models, and the
    range rule keeps the en dash right both as a minus sign and in ranges.
13. **The percent scale as an extracted fact (#66)**: `<field>_scale`
    occurrences per proportion field, checked like values; per value the
    sign, then a covering stated scale (a header only over its column, a row
    label only along its row), then the guess; a stated percent
    that only a proportion reading fits is an input error. See "The stated
    scale".
14. **Table 1 summary rows as their own list (#67; signed off
    2026-12-23)**: one summary per
    variable and group, statistics named as the checks' inputs, measures
    read on the scale printed with an ambiguous `1,234` refused; limits
    for summary-order not extracted in v1. See "Summaries (#67)".
15. **Hypothesis tests as their own list, naming the summaries they
    compare (#68; signed off 2026-12-23)**: the statistic in the field of what it is printed as, `p` read
    as a printed p, sidedness and pairing extracted as places that state
    them (no direction in v1), a table of counts as rows of cells. See
    "Hypothesis tests (#68)".
16. **Regression rows as their own list (#69; signed off 2026-12-23)**: fields named as `regression`'s
    inputs, the statistic one field whatever it is called, B taken where
    an odds ratio is printed too, the CI extracted but not mapped in v1.
    See "Regression rows (#69)".
17. **One entry per table of counts with percentages (#49; signed off
    2026-12-23)**: the extractor names the groups' columns, the variables'
    rows and the places stating "n (%)"; code reads the cells and makes the
    frequency rows, which are no part of the record. This replaces one
    entry per cell. Percentages in running text are out. Verified
    occurrences keep what the table says around them, for the rules. See
    "Frequency tables and rows (#49)".
18. **A summary's stated limits and scoring as places, not values (#49;
    signed off 2026-12-23)**: `limits` lists where the paper states the
    variable's possible range or eligibility limit, `scoring` where it
    states its items and how each is scored, in its own words; code reads
    the numbers. See "Summaries (#67)", Stated limits and Stated scoring.
19. **Cutoff sets are made by code, not extracted (#49; signed off
    2026-12-23)**: comparisons that differ only in
    their cutoff give one `cutoff-table` call. A comparison is left out if
    its cutoff is not one number with an optional sign and unit ("1,000" may
    be 1 or 1000, so it is not read), if a qualifier of it was lost in the
    provenance check, or if its group sizes are neither in its own table row
    or column nor at one place the whole set shares. Both group sizes must
    be known: a total alone is not enough. Only sensitivity, specificity and
    the printed cells (TP, FP, FN, TN) are used; a comparison that prints
    only cells may join a set. Two comparisons at one cutoff: the set is not mapped
    (`same-cutoff`).
20. **The abstract is read, the body goes first (#56; signed off
    2026-12-23)**: replaces the rule that a pointer into the abstract fails.
    See "The abstract beside the body (#56)". A count in the abstract is used only if the body
    prints no count for that item.
21. **How hand labels are compared (#51; not signed off. Faults 1 to 7 of issue #85 were fixed on
    2026-12-31, 8 to 10 are dropped with the labelling page: no paper is labelled by hand any
    more, ADR 0024, but the comparison is to be reused between extractions)**: items are matched by the
    places they share, then by their names and agreeing results. A value is correct with the same print at the
    labelled place, or with an agreeing one elsewhere (counted apart), and wrong if the
    field also holds a number that agrees with none labelled (or a name the labels give to another item). A
    name or quoted words are the same if one contains the other as whole words, and are reported apart from the
    numbers. Not labelled, so not measured: the stated percent scales
    (`<field>_scale`) and which summaries a test compares (`groups`). See
    `src/dtacheck/validation/compare.py`.
22. **How values were made, as quoted words (#75, #77, #83, #84; signed
    off 2026-12-31)**: word fields beside the values, all asked for in one prompt
    change. See "How a comparison's values were made" and ADR 0020.
