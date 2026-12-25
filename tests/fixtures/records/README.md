# Example paper records

Invented paper records (issue #43; ADR 0010): every number, name and
sentence is made up, and each record points into an invented JATS fixture
in `tests/fixtures/jats/`. Each lists every place where a
value is printed, and verifies against its document with no extraction
failure. The shape is described in `docs/paper-record.md`.

| File | Document | Case |
|---|---|---|
| `single_2x2.json` | `simple_table.xml` | one comparison: a plain 2×2 table, metrics in the text, counts in both |
| `cutoffs.json` | `cutoff_subgroup.xml`, Table 2 | a table split by cutoff: one comparison per cutoff |
| `cutoff_subgroup.json` | `cutoff_subgroup.xml`, Table 3 | a cutoff × subgroup split: one comparison per cell of the split |
| `text_only.json` | `cutoff_subgroup.xml`, paragraph `r2` | one reader's sensitivity and its CI, printed only in the text |
| `table_and_text.json` | `table_and_text.xml` | estimates and their CIs printed in a table and again in the text, each value with two occurrences |
| `table1.json` | `table1.xml` | no comparisons, six summaries (issue #67): one per variable and group of Table 1; see `tests/test_summaries.py` for the outcomes worked by hand |
| `tests.json` | `tests.xml` | seven summaries (the groups compared) and six tests (issue #68): one per reported test, naming its summaries by id or holding its table of counts; see `tests/test_hypothesis_tests.py` for the outcomes worked by hand |
| `regression.json` | `regression.xml` | five regression rows (issue #69), one per coefficient printed, the CI of the logistic rows included; see `tests/test_regression_rows.py` for the outcomes worked by hand |
| `frequencies.json` | `frequencies.xml` | two frequency tables (issue #49), of which code reads fourteen frequency rows; see `tests/test_frequency_rows.py` for the outcomes worked by hand |
| `occurrences_differ.json` | `occurrences_differ.xml` | two readers; a value printed differently in the table and the text (reader A's sensitivity `86.0` and `86%`, reader B's upper CI limit `90.0` and `90.5`): reader A's agree after rounding, so each of its units is one call (#63); reader B's disagree: a variant group for the unit that takes it (issue #46) |
