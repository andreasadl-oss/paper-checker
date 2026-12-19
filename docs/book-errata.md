# Slips found in the book

Slips found in Heathers, J. (2025) *An Introduction to Forensic
Metascience*, Version 1.0, https://doi.org/10.5281/zenodo.14871843, while
turning its worked examples into tests. They are kept here so they can be
reported to the author later if we choose to. None of them has been reported
yet.

Page numbers are the printed page numbers of the Zenodo PDF, kept in
`docs/book/` (they match
the PDF's page index). Every entry was checked against the rendered page,
not only against extracted text.

Conventions:

- **Confirmed**: the book contradicts itself or its own arithmetic.
- **Possible**: it looks wrong, but it may be intended, or the cause may be
  the source paper or the PDF.
- **Out of date**: right when the book was written, but no longer works
  as printed (e.g. a package's interface changed). Not a slip.
- A slip never changes what a test expects without a note saying so. Tests
  follow the book's numbers where they are consistent and say in a comment
  which reading they take where they are not.

When you work through a book example and find a slip, add it here and
point to it from the test comment.

## Confirmed

### 1. §4.1.3, p. 7: dropout sum uses 117 instead of 115

- **Book:** "(JH: 129+117+23 = 267, OK)"
- **Should be:** 129 + 115 + 23 = 267. The quoted paper, a few lines
  above, gives "115 refused to participate further". With 117 the sum
  is 269, not 267, so the note's own arithmetic is off by 2.
- **Effect on us:** none. `tests/test_participant_flow.py` uses 115, the
  printed count.
- **Status:** not reported.

### 2. §4.4.3, pp. 24–25: the quote says "well" but the table puts 63.7% in the SICK row

- **Book:** the quoted result is "63.7% of participants in the intervention
  were well, compared to 44.9% in the control group" (p. 24). The book's
  notation table (p. 24, end of §4.4.2) puts SICK in the first row (A, B) and WELL in the second (C, D),
  and uses A/(A+C) = 63.7%. Its filled table (p. 25) has SICK 58 / 40 and WELL
  33 / 49, and 58/91 = 63.7%.
- **Should be:** either the quote says "sick", or the rows are WELL then
  SICK. As printed, the quote and the table disagree on whether 63.7% are
  well or sick.
- **Effect on us:** none. The reconstruction is the same either way.
  `tests/test_contingency.py` follows the quote and calls 63.7% "well".
- **Status:** not reported.

### 3. §4.4.3, p. 25: "A+B = 91" should be "A+C = 91"

- **Book:** "Thus, A+B = 91, thus B+D = 89". In the same paragraph the
  intervention group is A+C ("the next solution, A+C=102").
- **Should be:** A+C = 91. In the book's own table A+B = 58 + 40 = 98.
- **Effect on us:** none.
- **Status:** not reported.

### 4. §4.4.3, p. 25: the control group next to 102 is 78, not 79

- **Book:** "the next solution, A+C=102, would imply B+D=79"
- **Should be:** 180 − 102 = 78. The argument is unchanged, since 102 / 78
  is even less balanced than 102 / 79.
- **Effect on us:** `tests/test_contingency.py` expects the 102 / 78
  table, and 35/78 = 44.9% confirms that 78 is the right size.
- **Status:** not reported.

### 5. §4.1.3, p. 6: the power-calculation line runs off the page

- **Book:** the monospaced line "Power calculation: "This gives a sample
  size of 142 in each group and sex with a total sample size of 5…" runs
  past the right margin and is clipped mid-number. The rest of the quote
  and its closing quotation mark are lost.
- **Should be:** the full line, wrapped. The number is probably 568
  (142 × 2 groups × 2 sexes), but that needs checking against Ballot et
  al. (1989).
- **Effect on us:** none. No test uses the power calculation.
- **Status:** not reported.

## Possible

### 6. §4.4.3, p. 24: χ²(1, 179) in the quote, but the test needs N = 180

- **Book:** "(χ2(1,179) = 6.407*, p=0.011)", with a total of 180 everywhere
  else.
- **Why it looks wrong:** the reconstructed table gives χ² = 6.4066 (no
  Yates correction) and p = 0.0114 only with N = 180. With Yates it is
  5.67. So 6.407 and p = 0.011 belong to N = 180, and "179" may be N − 1
  written in place of N. The quote is a constructed example, so the
  mismatch may also be deliberate, a planted inconsistency for the reader
  to find. The asterisk after 6.407 is not explained either.
- **Status:** not reported. Worth checking with the author before calling
  it a slip.

### 7. §4.1.3, p. 6: "Hb of 90 g/L" with no comparison sign

- **Book:** "Forty -five individuals with a hemoglobin (Hb) of 90 g/L were
  … excluded"
- **Why it looks wrong:** an exclusion threshold would normally read
  "< 90 g/L". The sign may have been lost in the quote or the PDF.
- **Status:** not reported. Check against Ballot et al. (1989) first.

### 8. §4.2.1, p. 12: the R code pairs Welch's standard error with Student's df

- **Book:** `t_stat <- (mean1 - mean2) / sqrt((sd1^2 / n1) + (sd2^2 / n2))`
  with `df <- n1 + n2 - 2`.
- **Why it looks wrong:** that standard error is Welch's (unpooled), and
  that df is Student's. Student's test pools the variances; Welch's uses the
  Welch–Satterthwaite df. With equal group sizes, as in the book's example
  (n = 30 and 30), the pooled and unpooled standard errors are the same,
  so the printed result (p = 0.6268801) is right. With unequal sizes and
  SDs the code gives neither test. The note on p. 13 says to try both
  tests, so this is probably a simplification for the example, not an
  error.
- **Effect on us:** none. `tests/test_independent_t.py` uses the book's
  example, where all readings agree. The check computes Student and Welch
  each in full.
- **Status:** not reported.

### 9. §4.2.2, p. 14: "-1.2/1.31, which is t=0.92"

- **Book:** "Hence, the t-statistic is -1.2/1.31, which is t=0.92,
  p=0.382."
- **Why it looks wrong:** -1.2/1.31 is -0.92. The sign is dropped. Many
  papers print |t|, and the sign only reflects which measurement came
  first, so this may be intended.
- **Effect on us:** none. The paired-t check ignores the sign of t;
  `tests/test_paired_t.py` tests both 0.92 and -0.92.
- **Status:** not reported.

### 10. §4.2.7, p. 20: "Q-value (pFDR)" next to Z scores, but §4.3 means Q with df

- **Book:** §4.2.7: "the most popular examples being the Q-value (pFDR) and
  good old-fashioned Z scores". §4.3, on the same page: StatCheck
  "recalculates t, F, χ2, Z and Q values relative to their presented
  p-values and degrees of freedom".
- **Why it looks wrong:** a q-value (Storey's positive false discovery
  rate) is an adjusted p, not a test statistic. It has no degrees of
  freedom and cannot be recomputed from one reported value: it needs every
  p in the family. The Q that StatCheck checks, and the one that sits next
  to Z, is a χ²-distributed test statistic with df, such as Cochran's Q for
  heterogeneity. "(pFDR)" may be a gloss attached to the wrong Q. It may
  also be intended, naming q-values as a second recalculable quantity.
- **Effect on us:** `checks/z_or_q.py` reads Q as χ²(df), as StatCheck
  does (ticket 11). q-value consistency is the multiple-testing check A2
  (ticket 17, `checks/multiple_testing.py`): q ≥ p is always tested, but a
  Storey q-value is not a BH value, so the BH recomputation runs only when
  the values are declared BH. §4.2.7 has no worked example, so
  `tests/test_z_or_q.py` uses hand-worked ones.
- **Status:** not reported.

### 12. §6.1, p. 41: Figure 9's x axis is labelled "Ratio of n1/n2", but it plots the mean

- **Book:** the text says the DEBIT graph "places the a/b ratio and the SD
  relationship on a plane" (p. 40); Figure 9's x axis reads "Ratio of
  n1/n2", from 0.0 to 1.0 (p. 41).
- **Why it looks wrong:** the points are labelled "mean; SD" (0.19; 0.35,
  0.93; 0.25, ...), and the curve peaks at 0.5, where the SD of 0/1 data
  is largest as a function of the mean b/N (p. 39). A ratio a/b or n1/n2
  is 1 at that peak and is not bounded by 1. The figure is scrutiny's
  vignette plot of its `pigs3` data, whose x values are means; scrutiny
  1.0.0's `debit_plot()` labels that axis "Mean". The label may come from
  an older scrutiny version.
- **Effect on us:** none. `tests/test_debit.py` reads the x values as
  means, with n = 1683 from `pigs3` (the figure does not print n).
- **Status:** not reported.

### 13. §4.7.1, p. 30: "t=18.79 and df=254, thus the actual p value is: ~3*10-50"

- **Book:** Group A (mean = 5.5, SD = 2.1, n = 125) against Group B
  (mean = 10.1, SD = 1.9, n = 131): "we can calculate t=18.79 and
  df=254, thus the actual p value is: ~3*10-50".
- **Why it looks wrong:** Confirmed. From the printed numbers, Student's t
  is 4.6 / sqrt(s²p (1/125 + 1/131)) with
  s²p = (124 × 4.41 + 130 × 3.61) / 254 = 4.0006, so t = 4.6 / 0.25009 =
  18.39, two-sided p = 1.3e-48. Welch gives t = 18.35, p = 3.9e-48 (SciPy
  `ttest_ind_from_stats`). No reading gives 18.79 or 3e-50. The point the
  book makes (p is far below .05) stands.
- **Effect on us:** none on the verdict. `tests/test_stalt.py` (STALT,
  issue 30) uses this example with t = 18.39 and p ≈ 1.3e-48, and points
  here.
- **Status:** not reported.

## Out of date

### 11. §4.4.1–4.4.2, pp. 21–24: `grim()` calls fail in scrutiny 1.0.0

- **Book:** `grim("3.51", n=30)` (p. 21); `grim(x = "5.27", n = 43)` and
  the calls after it (pp. 22–23); `grim(x = "0.491", n = 161)` and the
  calls after it, and `sapply(1:161, function(x) grim("0.491",x))`
  (pp. 23–24). Each passes the mean as a string and gives only n.
- **Now:** scrutiny 1.0.0 stops every one of these calls with "Need to
  specify `digits_x`". `x` must be a number, and `digits_x`,
  `items_averaged` and `data_type` have no defaults: for example
  `grim(x = 3.51, n = 30, digits_x = 2, items_averaged = 1,
  data_type = "integer")`. For percentages, `percent = TRUE` is
  deprecated in favour of `x_meaning = "percentage"`. The verdicts the
  book prints are unchanged: the new call gives FALSE for 3.51 with n = 30.
- **Effect on us:** none on the tests, which follow the book's numbers.
  The scrutiny fixture script (`tests/fixtures/scrutiny/grim.R`) uses the
  1.0.0 interface and asserts the version. Ticket 13 (GRIM on percentages,
  the 0.491 example) and the GRIMMER and DEBIT fixtures will need the new
  interface too.
- **Status:** not reported. This is the package's change, not the book's
  slip, so if it is passed on at all, it is passed on as a note for a
  later edition.
