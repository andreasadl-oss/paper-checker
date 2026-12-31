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

## `statcheck` (statistic-to-p, f-to-p, z-or-q, decision errors)

The same pattern serves R [`statcheck`](https://cran.r-project.org/package=statcheck),
which overlaps with `statistic-to-p` (t, χ² and r against p), `f-to-p`,
`z-or-q` and the note `decision-error`:

```
tests/fixtures/statcheck/statcheck.R          the R script (asserts statcheck 1.6.1, R 4.3.3)
tests/fixtures/statcheck/statcheck.csv        inputs, the APA string statcheck read, its verdicts
tests/test_statistic_to_p_statcheck.py        compares statistic-to-p with the t, χ² and r rows
tests/test_f_z_q_statcheck.py                 compares f-to-p and z-or-q with the F, Z and Q rows
tests/test_decision_error_statcheck.py        compares the note decision-error with statcheck's decision errors
```

statcheck is run through its public `statcheck()` on APA strings built
from whole numbers ("t(28) = 2.20, p = .036"; χ² written "chi2(2)", which
statcheck reads, so the file stays ASCII under R's C locale; a Z inside
parentheses, "(Z = 2.10, p = .036)", since statcheck finds a Z only after a
non-letter). The header line records the versions, alpha (.05) and
`pEqualAlphaSig = TRUE`; the decision-error columns come from the same runs. It is asked
two-tailed and one-tailed with `pZeroError = FALSE`, and with its defaults,
and the test compares each reading with ours. The deliberate differences
(one-sided fits accepted with a note, "= .000", a statistic printed as 0,
truncation, rounding twice) are listed in the test's docstring.

```bash
Rscript -e 'install.packages("statcheck", repos = "https://cloud.r-project.org")'
```

```bash
Rscript tests/fixtures/statcheck/statcheck.R
```

statcheck pulls in `pdftools` and `rmarkdown`; on Ubuntu the `r-cran-*`
packages (`r-cran-pdftools`, `r-cran-rmarkdown`, `r-cran-dt`, ...) save
building them; built from CRAN instead, they need `libuv1-dev`,
`libcurl4-openssl-dev`, `libssl-dev`, `libxml2-dev`, `libpoppler-cpp-dev`
and `libqpdf-dev`.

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
  10 decimals. `scrutiny` has no reading for a value rounded twice either,
  the other half of tier 2 (ADR 0003): the rows it says FALSE to and we give
  tier 2 for that reason are listed in each test (`ROUNDED_TWICE`) with the
  whole-number data that give them, and the test rounds those twice.
- Add a `source` column: which book page, or "invented: ...".
- In the Python test, state the mapping from `scrutiny`'s verdicts to our
  tiers in the module docstring, and assert it for every row. Any row
  where the two **legitimately** differ (a different rounding assumption)
  is listed in the test with the reason. An unexplained disagreement is a
  bug in one of them: find out which before committing. `grimmer` differs
  on 17 rows because it also accepts an SD with the denominator n (issue #81).
- Put rows **on both sides of every boundary** the tiers depend on, such
  as n = 10^decimals and n = 10^decimals − 1 for NOT_CHECKABLE. Random
  draws rarely land exactly on one.
- Check that the test can fail: break the check on purpose and see rows
  fail. Move each boundary by one (`>=` to `>`) as well.
