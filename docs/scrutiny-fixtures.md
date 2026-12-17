# `scrutiny` agreement fixtures

The release gate (ADR 0007) asks for agreement with R
[`scrutiny`](https://lhdjung.github.io/scrutiny/) wherever a check overlaps
with it (GRIM, GRIM on percentages, GRIMMER, DEBIT, ...). R is never a
runtime or test-time dependency, so the agreement is checked against a
committed fixture:

```
tests/fixtures/scrutiny/<check>.R    the R script that makes the fixture
tests/fixtures/scrutiny/<check>.csv  its output: inputs and scrutiny's verdicts
tests/test_<check>_scrutiny.py       compares dtacheck with the .csv
```

The first one is GRIM (`grim.R`, `grim.csv`, `tests/test_grim_scrutiny.py`).
GRIM on percentages follows it (`grim_percentage.R`,
`grim_percentage.csv`, `tests/test_grim_percentage_scrutiny.py`), then
GRIMMER (`grimmer.R`, `grimmer.csv`, `tests/test_grimmer_scrutiny.py`), then
DEBIT (`debit.R`, `debit.csv`, `tests/test_debit_scrutiny.py`).

## Regenerating a fixture

Needs R and `scrutiny` (the version the script asserts). From the
repository root:

```bash
Rscript -e 'install.packages("scrutiny", repos = "https://cloud.r-project.org")'
```

```bash
Rscript tests/fixtures/scrutiny/grim.R
Rscript tests/fixtures/scrutiny/grim_percentage.R
Rscript tests/fixtures/scrutiny/grimmer.R
Rscript tests/fixtures/scrutiny/debit.R
```

The script overwrites the `.csv`. Its first line records the `scrutiny` and
R versions that produced it. The script fixes its random seed, so the same
versions give the same file; review the diff before committing.

## Writing one for a new check

- **Inputs** follow ADR 0001: the book's examples for that check, plus
  invented numbers. Never a paper found during this project.
- Build printed values as **text from whole numbers** in R, so their
  decimals are exact, and write them to the `.csv` as text. Python reads
  them with `Reported`, as a user would type them; R gets the number and
  the decimals separately (`digits_x` in `scrutiny` 1.0.0).
- Mix values drawn at random (mostly inconsistent) with honest values
  computed from whole-number data and rounded, some nudged by one unit,
  so the fixture holds consistent cases, near misses and ties.
- Ask `scrutiny` for **every reading the check's tiers depend on**. GRIM
  asks `rounding = "up_or_down"` (accepts a tie rounded either way, like
  our closed intervals) and `rounding = "trunc"`, which separates tier 2
  from tier 1. Always pass the data-type declaration explicitly. When a
  tier depends on readings `scrutiny` has no option for (GRIMMER's tier 2
  covers the mean rounded and the SD truncated, or the reverse, while its
  `rounding` applies to both), get them another way and say how in the
  script: `grimmer.R` pins each whole sum with an exact mean printed to
  10 decimals.
- Add a `source` column: which book page, or "invented: ...".
- In the Python test, state the mapping from `scrutiny`'s verdicts to our
  tiers in the module docstring, and assert it for every row. Any row
  where the two **legitimately** differ (a different rounding assumption)
  is listed in the test with the reason. An unexplained disagreement is a
  bug in one of them: find out which before committing.
- Put rows **on both sides of every boundary** the tiers depend on, such
  as n = 10^decimals and n = 10^decimals − 1 for NOT_CHECKABLE. Random
  draws rarely land exactly on one.
- Check that the test can fail: break the check on purpose and see rows
  fail. Move each boundary by one (`>=` to `>`) as well.
