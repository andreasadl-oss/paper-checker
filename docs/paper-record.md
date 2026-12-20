# The paper record (draft for sign-off)

Issue #43, spec #54 (Pipeline v1). The **paper record** is the interface
between any extractor and the checks (ADR 0002, ADR 0008). An extractor (an
LLM, a person, a later rule-based reader) fills it. The **provenance check**
then keeps only the values that are printed where their pointer says, and
mappers (#46) turn what is left into check inputs.

Code: `src/dtacheck/schema/record.py` (the models, pydantic v2) and
`src/dtacheck/schema/provenance.py` (`normalise`, `verify`). Tests:
`tests/test_paper_record.py`, `tests/test_provenance.py`. Examples:
`tests/fixtures/records/`. All of them are invented (ADR 0010).

## Shape

A paper record is a flat list of **comparisons**. A comparison is one index
test against one reference standard in one population, singled out by
optional **qualifiers** (`cutoff`, `subgroup`, `reader`, `other`). Every
value is a **printed** string: the text as the paper prints it, plus a
pointer to where.

```
PaperRecord
  schema_version: 1
  document: str                    # Document.id of the normalised document
  comparisons: [Comparison]

Comparison
  id: str                          # unique in the record
  index_test, reference_standard: Printed?
  qualifiers: [{kind: cutoff | subgroup | reader | other, value: Printed}]
  n_pos, n_neg, n_total, tp, fp, fn, tn: Printed?
  sensitivity, specificity, ppv, npv, accuracy, prevalence: Printed?
  <metric>_ci_lower, <metric>_ci_upper: Printed?   # 95% CI, each limit apart

Printed = {text: str, source: Pointer}
Pointer = {kind: "cell", table, row, col}          # the adapter's slot grid, from 0, header rows included
        | {kind: "text", paragraph}                # a body paragraph; the check finds the span
        | {kind: "footnote", table, footnote}      # a table footnote
```

The value names are the check inputs' (`dtacheck two-by-two --help`,
`dtacheck sens-spec-ci --help`). A paper record serialises to and from JSON.

An invented example (`tests/fixtures/records/text_only.json`, shortened):
one reader's sensitivity, printed only in the text of
`tests/fixtures/jats/cutoff_subgroup.xml`:

> Reader B, reading the images blind, had a sensitivity of 78.6% (95% CI
> 63.2–89.7) against clinical follow-up in the 42 patients with the
> condition.

```json
{
  "schema_version": 1,
  "document": "PMC0000044",
  "comparisons": [{
    "id": "reader-b",
    "index_test": {"text": "test Z", "source": {"kind": "text", "paragraph": "m1"}},
    "reference_standard": {"text": "clinical follow-up", "source": {"kind": "text", "paragraph": "r2"}},
    "qualifiers": [{"kind": "reader", "value": {"text": "Reader B", "source": {"kind": "text", "paragraph": "r2"}}}],
    "n_pos": {"text": "42", "source": {"kind": "text", "paragraph": "r2"}},
    "sensitivity": {"text": "78.6%", "source": {"kind": "text", "paragraph": "r2"}},
    "sensitivity_ci_lower": {"text": "63.2", "source": {"kind": "text", "paragraph": "r2"}},
    "sensitivity_ci_upper": {"text": "89.7", "source": {"kind": "text", "paragraph": "r2"}}
  }]
}
```

The other examples: a single 2×2 table (`single_2x2.json`), a table split
by cutoff (`cutoffs.json`, one comparison per cutoff) and a cutoff ×
subgroup split (`cutoff_subgroup.json`, one comparison per cell of the
split, each with two qualifiers).

## The provenance check

`verify(record, document) -> VerifiedRecord`. For each value:

1. Resolve the pointer. A table, row, column, paragraph or footnote that
   does not exist is `no-such-target`. A paragraph, or a table, in the
   abstract (`Section.part == "abstract"`) is `not-body`: v1 reads the
   JATS body only. A table outside any section (`floats-group`, `back`)
   counts as body.
2. **Normalise** the printed string and the target text the same way:
   whitespace runs (including no-break, thin and narrow spaces) to one
   space; the minus-sign variants U+2212, U+2012, U+FE63, U+FF0D and the
   en dash U+2013 to `-`; a middle dot `·`, and a comma between two
   digits, to `.`.
3. Find the first occurrence that is a **token**: not preceded by a digit
   or a decimal mark; not followed by a digit, or by a decimal mark and a
   digit; and not preceded by a minus sign that the printed value leaves
   out. So `87` matches in `87%` and `87 (80–92)`, not in `187`, `87.5` or
   `0.87`.
4. Found: the value is kept as a `Verified` value, with `start`, `end` (into
   the cell's, paragraph's or footnote's text as the document has it) and
   `found`, exactly the characters there. Not found: `absent`.

A value that fails is dropped and recorded as an **extraction failure**
(`Failure`: comparison id, field, printed text, pointer, reason). It is
never repaired and never searched for elsewhere. A failed qualifier is
dropped from its comparison, and its failure names the comparison.
`VerifiedRecord.failure_counts()` gives the failures in the paper per
reason, for the inventory (#47).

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

## Decisions for sign-off

Each default, the alternative, and what the alternative would cost.

1. **Unit = comparison, flat list.** One comparison per index test ×
   reference standard × population, with qualifiers (cutoff, subgroup,
   reader, other); a cutoff × subgroup split gives one comparison per
   cell. One comparison is one set of check calls (#46).
   *Alternative:* nested groups (test → cutoff → subgroup). *Cost:* the
   nesting order differs between papers (subgroup within cutoff or the
   other way round), the extractor must choose it, and mappers must walk
   it. Flat keeps each comparison self-contained; the price is repeating
   the index test and reference standard in each.
2. **Fields per comparison**, all optional, named as the check inputs:
   n_pos, n_neg, n_total, tp, fp, fn, tn, sensitivity, specificity, ppv,
   npv, accuracy, prevalence, and a 95% CI for each metric as two printed
   values (`<metric>_ci_lower`, `<metric>_ci_upper`), each with its own
   pointer. *Alternative:* a CI as one printed string ("80–92").
   *Cost:* the check would have to split it, and a pointer could not say
   which limit is where when they are printed apart. *Alternative:* a
   nested `{value, ci_lower, ci_upper}` per metric. *Cost:* none much;
   flat names make the failure list read directly ("sensitivity_ci_lower").
3. **Only what is printed.** No derived values: a value not printed is
   absent, and a mapper may derive it (n_neg = n_total − n_pos). Values,
   counts included, are strings as printed ("87%", "0·87", "45/50").
   *Alternative:* let the extractor fill derived values, or parse numbers.
   *Cost:* a derived value has no printed source, so provenance cannot
   check it, and the LLM would be doing arithmetic (ADR 0002).
4. **Provenance pointer**: `cell` (table, row, col on the adapter's slot
   grid), `text` (paragraph id only; the check finds the span), `footnote`
   (table, footnote). Body only. *Alternative:* character offsets from the
   extractor. *Cost:* the LLM spike (#40) found the model's character
   offsets wrong about 70% of the time, while cell pointers always passed;
   offsets would turn most text values into failures. The price of the
   default: when a paragraph prints the same string twice, the first token
   occurrence is taken, which may not be the one the extractor meant (the
   value is the same string either way).
5. **Provenance check** as above: normalise both sides the same way, a
   token match in exactly the target, otherwise an extraction failure with
   a reason (`absent`, `no-such-target`, `not-body`). *Alternative:* fuzzy
   matching, or searching nearby cells. *Cost:* a value could pass from the
   wrong place; the decided rule (spec #54) is never repaired. Two
   tightenings of the brief's token rule, each with a test: a match right
   after a decimal mark is refused even without a digit before it (so `87`
   does not pass from `.87`), and a minus sign is never dropped (so `0.5`
   does not pass from `–0.5`).
6. **pydantic v2** models, generic over the value type: the extractor's
   record has `Printed` values, the verified record `Verified` values (with
   span), in the same shape. `schema_version: 1`. *Alternative:*
   dataclasses, as the adapter uses. *Cost:* JSON validation and the
   schema the LLM libraries need would be written by hand; every library
   compared in #40 takes pydantic models.

## Open questions

- **Captions** are not a pointer target. The adapter keeps a table's
  caption but gives it no address, and the index test or a cutoff is often
  named only there ("Test Z at three cutoffs"). Add a `caption` pointer
  (table id)? In the examples the index test points to a Methods paragraph.
- **Spacing before `%`.** Whitespace is collapsed, not removed, so a
  printed `87%` fails against `87 %`. Remove spaces before `%` on both
  sides?
- **Thousands commas.** `1,234` normalises to `1.234` on both sides, so it
  matches itself, but a printed `1234` fails against `1,234`.
- **Population.** It is implicit (the whole study) unless a `subgroup`
  qualifier says otherwise. Is a separate field needed, e.g. for "patients
  with a valid index test result"?
- **Tables only as images** have no cells, so a pointer into one is
  `no-such-target`; the inventory (#47) records such tables apart.
