# 01: Scatter plots: digitised points against the reported statistics (§7.1)

Status: needs-triage

**What to build:** A researcher digitises a scatter plot (WebPlotDigitizer,
Plot Digitizer, metaDigitize: the book's §7.1 tools) and enters the points
with the statistics the paper reports for the same data (n, r, mean, SD,
median, IQR, regression slope). dtacheck recomputes those statistics from
the points and says whether the two agree. Manual mode, experimental.

**Book example (checked on the rendered page, pp. 43–44):** Khadilkar et
al. (2010), Figure 11, dietary calcium against the rise in 25-OHD, n = 25.
- Median X printed 438 (IQR 354–555); from the digitised points 441
  (355–575). The book calls this "very close", "a certain degree of
  imprecision is inevitable".
- r printed 0.8; recomputed 0.89 (Pearson). The book: "weak evidence of a
  problem ... but would serve as a flag".
- The book prints only the first 4 of the 25 points. For a test we would
  digitise the figure from the book's own page 44 ourselves (a book
  fixture under ADR 0010), and record the tolerance used.
- Read as printed (ADR 0003's rounding rule), r = 0.8 means [0.75, 0.85),
  so 0.89 is outside it, not just "similar". Whether that survives
  digitisation error is the main question below.
- Book slip (not arithmetic, not entered in errata): the text says "Below
  in Figure 2" for the Plot Digitizer screenshot, which is Figure 12.

**Why it is not just another deterministic check.** Every other check
reads printed numbers exactly or as rounding intervals. Digitised points
carry measurement error (pixel resolution, marker size, axis calibration),
and points can hide each other. A tier-1 flag must be a proven
impossibility (ADR 0003), so whatever is flagged must hold for every point
set within a stated tolerance, and with points possibly missing.

**Questions to settle (triage):**
- **Tier, signal or note?** Options:
  - *Tier, under a declared tolerance:* each point is a box of ± tolerance
    (declared by the user, shown in the output, like `declared` bounds in
    `sd-or-se`); flag only if no point set in the boxes gives the reported
    value's rounding interval. Exact bounds on r over boxes are not
    trivial (r is not monotone in each coordinate); medians and means are.
  - *Signal only* (ADR 0005): calibrated on simulated digitisation error.
  - *Split:* the count is a tier, the rest a signal or a note.
- **Point count against n.** Overplotting only ever hides points, so more
  distinct points than the reported n is a robust impossibility (unless
  the plot pools groups or time points; the user declares it shows one
  sample). Fewer points than n is never a flag. Probably the cheapest,
  most defensible part, and possibly a first ticket on its own.
- **Which statistics.** r (needs ticket 28's r(df) handling to share
  `recompute.py`), regression slope and intercept (a drawn fit line can
  also be digitised), mean/SD, median/IQR (quantile definitions differ:
  try R's types, as other checks try variants).
- **Pairing.** The user says which reported value belongs to the plot;
  never guessed (as with relations in `participant-flow`).
- **Placement in the catalogue.** §7 is not in `docs/check-catalogue.md`
  at all; add a row (number, Det. column, Applies, Extraction).

**Not in the pipeline (ADR 0002, 0006):** the pipeline reads JATS XML
text; figures there are raster images. Getting points out of them is a
computer-vision task (axis calibration from tick labels, marker
detection, overlap, fit lines and legends in the way), not the LLM
extraction the pipeline does, and the ≥ 95% extraction gate (ADR 0007)
would have to hold per point. Revisit only after the pipeline exists.

**Blocked by:** none for the count; 28 for r against a printed r.

- [ ] Triage decision on tier / signal / split, recorded (ADR if it
      changes what a tier can rest on)
- [ ] Figure 11 digitised from the book page, points and tolerance in
      `tests/fixtures/`, the book's figures (441, 355–575, r = 0.89)
      reproduced as tests
- [ ] Hand-worked examples, invented, for each statistic and for the
      count against n (more points than n; fewer, not flagged)
- [ ] Catalogue row for §7.1
