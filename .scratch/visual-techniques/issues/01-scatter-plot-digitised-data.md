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

**Automatic digitising (the pipeline route), discussed 2026-12-17.** The
user proposed ScatterAct (Bloomberg; the book's §7.1 lists it) so that
images could go through without a person. As of 2026-12-17 it cannot be
used as a dependency:
- archived (read-only since Jul 2026); last commit Jun 2018, two commits;
  the README calls it "not an attempt at creating an actual open source
  project", "meant to support the paper" (arXiv 1704.06687);
- pinned to `tensorflow==0.10.0rc0`, numpy 1.10, opencv 2.4, Tesseract
  3.02 via pyocr: the Python 2.7 era, no route to a current install;
- no pretrained weights: three models (points, ticks, tick labels) are
  trained by the user on 25,000 generated plots;
- scatter plots only; licence and accuracy not checked yet.

So the method is usable, the package is not. The way to keep the
dependency out of the core is the existing seam (ADR 0002): a figure
**adapter** turns an image into points, with provenance (pixel
coordinates and the axis calibration), and the check takes points only,
whoever produced them (a person with WebPlotDigitizer, or a model).
Any vision stack lives in an optional extra (`dtacheck[figures]`) or a
separate package, never in the checks. The JATS pipeline (ADR 0006) has
figures as raster images only; the ≥ 95% extraction gate (ADR 0007)
would apply to the points. Manual-mode first. The digitiser itself (our own, small, with WPD as a
reference only) is ticket 02.

**Testing the digitiser on good plots** (user's point, 2026-12-17):
before any flag rests on digitised points, measure the digitiser's error.
Render plots from known data (sizes, marker shapes, overlap, JPEG
compression, fit lines), digitise, and record the error in r, mean,
median and point count. That error sets the default tolerance, and is the
calibration ADR 0005 asks of a signal anyway. Add real plots of open
data, where the true values are known.

**What a matching n does and does not mean.** If the point count equals
the reported n, the plot very likely shows the analysed sample, so its r
should match the reported r: the precondition for comparing them.
It is not enough for a flag on its own: the printed r is a rounding
interval, the points carry digitising error, and the paper may report
Spearman, not Pearson (the book's example does not say which). Try both,
as other checks try variants, and flag only if neither fits within the
tolerance.

**Blocked by:** none for the count with hand-digitised points; 02 for
points from an image; 28 for r against a printed r.

- [ ] Triage decision on tier / signal / split, recorded (ADR if it
      changes what a tier can rest on)
- [ ] Figure 11 digitised from the book page, points and tolerance in
      `tests/fixtures/`, the book's figures (441, 355–575, r = 0.89)
      reproduced as tests
- [ ] Hand-worked examples, invented, for each statistic and for the
      count against n (more points than n; fewer, not flagged)
- [ ] Calibration on rendered plots of known data, before any flag
- [ ] Catalogue row for §7.1
