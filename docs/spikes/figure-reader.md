# Spike: a small figure reader (ticket #36)

Can a small reader of our own (Pillow to load the image, `scipy.ndimage`
to find marks) read scatter plots and empirical ROC curves accurately
enough for checks to rest on? This page gives the measurements and proposes
go/no-go thresholds. **The decision is the user's.**

Code, tests and result tables: `spikes/figure_reader/` (outside the
`dtacheck` package; spike-only requirements in its `requirements.txt`).

## Short answer

- **ROC curves (#39): the measurements support go.** Every corner of every
  empirical ROC snapped to the right (FP, TP) grid point in all 690 plots
  where a grid step was at least about 3.5 px (23 of 24 conditions: up to
  n = 100 × 100 at 100 dpi, JPEG down to quality 50, gridlines, legend,
  chance diagonal, axes exactly 0–1). It failed only at n = 200 × 200, where
  a step (1.8 px) is narrower than the line. In that case the ticket's rule
  (snap only when a step is wider than twice the tolerance) would not snap.
- **Scatter plots (#38): the reader is accurate, but the figures often
  hide points.** Whenever every marker was distinct, the error in r was at
  most 0.002 and the error in the median and quartiles at most 1.2 px. But
  at n = 25, every marker was distinct in only 40% of plots drawn with
  matplotlib's default markers, and at n ≥ 50 in none. The book's
  Figure 11 shows 22 blobs for n = 25. Where the 3 hidden points sit moves r
  between 0.80 and 0.91, so the book's own flag (printed r = 0.8 against
  0.89) does not survive. See "Reading for #38" below.

## What was built

- **Reader** (`reader.py`). Input: an image plus four numbers the user
  types (the values of the first and last tick on each axis). The plot frame
  and the tick marks are found in the image (or can be given). Linear axes
  only, no OCR.
  - `calibrate(px_a, px_b, val_a, val_b)`: the pixel↔data map of one axis.
  - `read_scatter(image, frame, calibration, exclude=())`: one centroid per
    marker (connected components). Holes smaller than a marker are filled,
    so open markers read as filled. An opening of about 0.6 marker widths
    removes lines and most text. Blobs more than 1.8 times a marker's area,
    or longer than a marker by more than max(2 px, 35%), are **reported as
    overlaps and never counted as points**. Output: points (data units and
    pixel position), overlaps, and a tolerance of half a marker plus half a
    pixel, in data units. `exclude` takes boxes the user marks as not data
    (a legend, a title).
  - `read_step_line(image, frame, calibration)`: the topmost run of ink in
    each column is the curve, so a chance diagonal below the curve is
    ignored. Corners come from the vertical steps. Where the line runs into a
    spine (axes exactly 0–1), it is continued to the frame's corner.
    Tolerance: half the line width plus half a pixel.
  - `find_frame`, `find_ticks`: spines as long dark lines; ticks as short
    marks just outside the bottom and left spines.
- **Render script** (`render.py`, seeded): 29 scatter conditions and 24 ROC
  conditions, 30 plots each (1,590 images), with the true data, true pixel
  positions and true ticks saved beside each image. The same command writes
  the same files (checked byte for byte).
- **Harness** (`measure.py`): scores the reader against the saved truth.
  The tick values the "user" types are the true first and last tick in
  view. Frame and tick detection were checked against the true tick pixels
  and passed in every plot, so no fallback was needed.
- **Tests** (`spikes/figure_reader/tests/`, 28): hand-drawn arrays with
  hand-worked expected values, plus the truth generator and the harness.

Reproduce (needs poppler's `pdftoppm`/`pdfimages` for Figure 11):

```
pip install -r spikes/figure_reader/requirements.txt
cd spikes/figure_reader
python render.py OUT --reps 30      # about 2 minutes
python measure.py OUT RESULTS       # about 3 minutes
python figure11.py > results/figure11.txt
python -m pytest tests
```

## Scatter plots

Base condition: n = 25, filled black circles of 6 pt (8.3 px), 6.4 × 4.8 in
at 100 dpi, PNG, no grid, line or legend. Each condition changes one
thing. "booklike" imitates Figure 11: a fitted line, a bold title inside
the frame, 4.6 × 3 in at 250 dpi, JPEG quality 75. "_boxed_out" re-reads
the same plots with the legend or title boxed out as the user would.

Columns:

- **all read**: share of plots in which every true point was read exactly
  once, nothing else was read, and there was no overlap blob.
- **distinct exact**: share of plots in which every marker that touches no
  other (nominal edges more than 2 px apart) was read, with no pickups.
- **% hidden**: share of true points inside a reported overlap blob.
- **pickups**: read points that are not data.
- **pos err**: 95th percentile over plots of each plot's largest centroid
  error.
- **tol**: the reader's tolerance in px.
- **r err**: absolute error in Pearson r. The "all read" column covers
  plots where every point was read; the "distinct only" column covers all
  plots and uses only the points the reader counts.
- **median / quartile err**: absolute error in X's median and quartiles, in
  px, over "all read" plots (R's types 7 and 6).

| condition | n | all read | distinct exact | % hidden | pickups / plot | pos err px | tol px | r err, all read (max) | r err, distinct only (p95) | median err px (max, t7) | quartile err px (max, t7 / t6) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 25 | 0.40 | 1.00 | 9.1 | 0 | 1.4 | 5 | 0.002 | 0.112 | 0.7 | 0.8 / 0.6 |
| n10 | 10 | 0.97 | 1.00 | 0.7 | 0 | 1.4 | 5 | 0.002 | 0.002 | 0.5 | 0.8 / 0.7 |
| n50 | 50 | 0 | 0.93 | 14.5 | 0 | 2.0 | 5 | – | 0.056 | – | – |
| n100 | 100 | 0 | 0.80 | 34.9 | 0 | 2.2 | 5 | – | 0.077 | – | – |
| n200 | 200 | 0 | 0.73 | 55.4 | 0 | 2.1 | 5 | – | 0.113 | – | – |
| n500 | 500 | 0 | 0.43 | 69.5 | 0 | 2.0 | 5 | – | 0.094 | – | – |
| size 3 pt | 25 | 0.63 | 0.97 | 3.1 | 0 | 1.4 | 3 | 0.001 | 0.039 | 0.6 | 0.7 / 0.8 |
| size 10 pt | 25 | 0.07 | 1.00 | 14.7 | 0 | 1.5 | 7 | 0.000 | 0.082 | 0.2 | 0.5 / 0.5 |
| square | 25 | 0.30 | 0.97 | 6.9 | 0 | 1.6 | 5 | 0.002 | 0.054 | 0.5 | 0.7 / 0.5 |
| triangle | 25 | 0.40 | 1.00 | 6.5 | 0 | 2.3 | 4.5 | 0.001 | 0.032 | 0.7 | 0.7 / 0.6 |
| diamond | 25 | 0.50 | 0.93 | 5.1 | 0 | 1.5 | 5 | 0.001 | 0.027 | 0.6 | 0.7 / 0.8 |
| open circle | 25 | 0.23 | 1.00 | 8.5 | 0 | 0.6 | 5 | 0.000 | 0.064 | 0.8 | 0.8 / 0.9 |
| x | 25 | 0.63 | 1.00 | 3.9 | 0 | 1.3 | 2 | 0.002 | 0.039 | 0.7 | 0.8 / 0.7 |
| blue markers | 25 | 0.27 | 0.90 | 9.1 | 0 | 1.6 | 5 | 0.001 | 0.076 | 0.4 | 0.7 / 0.5 |
| light grid | 25 | 0.27 | 0.97 | 7.1 | 0 | 1.5 | 5 | 0.001 | 0.066 | 0.7 | 0.9 / 0.6 |
| black grid | 25 | 0.37 | 1.00 | 5.6 | 0 | 1.8 | 5 | 0.002 | 0.032 | 0.4 | 0.7 / 0.8 |
| fitted line | 25 | 0.37 | 1.00 | 6.8 | 0 | 1.4 | 5 | 0.001 | 0.034 | 0.5 | 0.7 / 0.6 |
| legend | 25 | 0 | 0 | 4.4 | **2.5** | 1.5 | 5 | – | 0.455 | – | – |
| legend, boxed out | 25 | 0.43 | 1.00 | 4.4 | 0 | 1.5 | 5 | 0.001 | 0.063 | 0.6 | 0.7 / 0.7 |
| title inside | 25 | 0 | 0 | 5.9 | **4.5** | 1.9 | 5 | – | 0.298 | – | – |
| title, boxed out | 25 | 0.23 | 1.00 | 5.7 | 0 | 1.4 | 5 | 0.001 | 0.050 | 0.7 | 0.6 / 0.4 |
| 72 dpi | 25 | 0.37 | 0.97 | 6.5 | 0 | 1.1 | 4 | 0.002 | 0.069 | 0.8 | 0.7 / 0.6 |
| 200 dpi | 25 | 0.43 | 0.87 | 6.9 | 0 | 1.5 | 9 | 0.001 | 0.043 | 1.1 | 1.1 / 1.1 |
| 300 dpi | 25 | 0.40 | 0.97 | 6.4 | 0 | 2.3 | 13 | 0.001 | 0.078 | 0.6 | 0.8 / 0.8 |
| small (3.2 × 2.4 in) | 25 | 0.07 | 1.00 | 20.7 | 0 | 1.7 | 5 | 0.002 | 0.091 | 0.5 | 0.5 / 0.5 |
| JPEG q95 | 25 | 0.43 | 1.00 | 5.3 | 0 | 1.4 | 5 | 0.001 | 0.043 | 0.8 | 0.8 / 0.6 |
| JPEG q75 | 25 | 0.20 | 1.00 | 10.1 | 0 | 1.4 | 5 | 0.001 | 0.076 | 0.4 | 0.8 / 0.5 |
| JPEG q50 | 25 | 0.33 | 1.00 | 6.4 | 0 | 1.5 | 5 | 0.001 | 0.047 | 0.7 | 0.7 / 0.5 |
| JPEG q25 | 25 | 0.37 | 1.00 | 7.7 | 0 | 1.4 | 5 | 0.002 | 0.021 | 0.5 | 0.8 / 0.7 |
| booklike | 25 | 0 | 0 | 12.8 | **4.5** | 2.3 | 9 | – | 0.264 | – | – |
| booklike, boxed out | 25 | 0.17 | 0.77 | 11.9 | 0 | 2.7 | 9 | 0.001 | 0.075 | 0.4 | 1.0 / 0.7 |
| booklike n100 | 100 | 0 | 0 | 40.4 | **5.1** | 3.0 | 9 | – | 0.176 | – | – |
| booklike n100, boxed out | 100 | 0 | 0.07 | 40.3 | 0 | 3.2 | 9 | – | 0.098 | – | – |

Full tables, with the mean and more columns: `spikes/figure_reader/results/`.

What the numbers say:

- **Position.** Every matched marker lay within the reader's own tolerance
  (100% in every condition). Gridlines (light or black), a fitted line,
  open markers, an "x", blue markers and JPEG down to quality 25 did not
  hurt.
- **Statistics from a complete read** are essentially exact: r within
  0.002, the mean within 0.9 px, the median and quartiles within 1.2 px,
  for both quantile types. The reader's error is far below its stated
  tolerance.
- **Overplotting is the problem, not the reader.** At n = 25 with default
  6-pt markers, 9% of points sit in overlap blobs and only 40% of plots
  show every point separately (7% on a small figure, 7% with 10-pt
  markers). If r is computed from the distinct points alone, its error has
  a 95th percentile of 0.02 to 0.11 across conditions at n = 25 (text boxed
  out).
- **Touching markers.** Two markers whose nominal edges are only 2–3 px
  apart (2–4 px on the blurred 250-dpi JPEGs) are joined by anti-aliasing.
  They are reported as one overlap, which is what "distinct exact" below 1
  means (blue, 200 dpi, booklike, n ≥ 50). Markers
  that overlap heavily form a blob barely larger than one marker. The
  reader counts such a blob as **one** point (up to 1.5% of points at
  n = 25; 2 of 750 in base). That gives fewer points, never more.
- **More points than are there** (what #37 flags) happened only with text
  or a legend inside the frame that the user had not boxed out: 15 of 30
  legend plots, 24 of 30 title plots and 14 of 30 booklike plots. A filled
  "o" in a bold title looks like a marker. In the 750 plots without text or
  a legend inside the frame, and in all 120 boxed-out re-reads, the reader
  never read more points than were drawn. Boxing out removed every pickup.
  It hides the points under the box (0.03–1.0 per plot), which can only
  lower the count.

## ROC curves

Base condition: n_pos = n_neg = 20, a black line of 1.5 pt, 4.8 × 4.8 in at
100 dpi, PNG, axes −0.02 to 1.02. Scores are continuous (no ties), so the
curve is a staircase.

Columns:

- **snapped exact**: share of plots in which the corners, snapped to the
  nearest (FP/n_neg, TP/n_pos), gave exactly the true list of 2×2 tables.
- **corner err**: largest error of a read corner, in px, before snapping.
- **step**: the smaller grid step, 1/n, in px.
- **step / 2 tol**: the ratio in #39's snapping rule.

| condition | n_pos × n_neg | corner count exact | snapped exact | corner err px (max) | tol px | step px | step / 2 tol | AUC err (max) | AUC err, snapped |
|---|---|---|---|---|---|---|---|---|---|
| base | 20 × 20 | 1.00 | 1.00 | 0.7 | 1.5 | 17.7 | 5.9 | 0.003 | 0 |
| 5 × 5 | | 1.00 | 1.00 | 0.4 | 1.5 | 71.0 | 23.7 | 0.002 | 0 |
| 10 × 10 | | 1.00 | 1.00 | 0.6 | 1.5 | 35.5 | 11.8 | 0.002 | 0 |
| 50 × 50 | | 1.00 | 1.00 | 0.7 | 1.5 | 7.1 | 2.4 | 0.002 | 0 |
| 100 × 100 | | 1.00 | 1.00 | 0.7 | 1.5 | 3.6 | 1.2 | 0.002 | 0 |
| 20 × 80 | | 1.00 | 1.00 | 0.7 | 1.5 | 4.5 | 1.5 | 0.002 | 0 |
| 80 × 20 | | 1.00 | 1.00 | 0.7 | 1.5 | 4.4 | 1.5 | 0.002 | 0 |
| **200 × 200** | | **0** | **0** | – | 1.5 | 1.8 | 0.6 | 0.004 | 0.005 |
| line 0.75 pt | | 1.00 | 1.00 | 1.3 | 1.0 | 17.7 | 8.9 | 0.002 | 0 |
| line 3 pt | | 1.00 | 1.00 | 0.7 | 2.5 | 17.7 | 3.6 | 0.003 | 0 |
| chance diagonal | | 0.87 | 1.00 | 2.4 | 1.5 | 17.7 | 5.9 | 0.003 | 0 |
| 50 × 50, diagonal | | 0.93 | 1.00 | 1.1 | 1.5 | 7.1 | 2.4 | 0.002 | 0 |
| light grid | | 1.00 | 1.00 | 0.7 | 1.5 | 17.7 | 5.9 | 0.003 | 0 |
| legend | | 1.00 | 1.00 | 0.7 | 1.5 | 17.7 | 5.9 | 0.002 | 0 |
| blue line | | 1.00 | 1.00 | 0.7 | 1.5 | 17.7 | 5.9 | 0.003 | 0 |
| axes exactly 0–1 | | 1.00 | 1.00 | 1.0 | 1.5 | 18.4 | 6.2 | 0.003 | 0 |
| 0–1, 50 × 50, JPEG q75 | | 1.00 | 1.00 | 1.0 | 1.5 | 7.4 | 2.5 | 0.004 | 0 |
| 72 dpi | | 1.00 | 1.00 | 1.1 | 1.5 | 12.8 | 4.3 | 0.002 | 0 |
| 200 dpi | | 1.00 | 1.00 | 0.7 | 2.5 | 35.5 | 7.1 | 0.001 | 0 |
| 300 dpi | | 1.00 | 1.00 | 0.7 | 3.5 | 53.3 | 7.6 | 0.001 | 0 |
| small (3 × 3 in), 50 × 50 | | 1.00 | 1.00 | 0.7 | 1.5 | 4.5 | 1.5 | 0.003 | 0 |
| JPEG q75 | | 1.00 | 1.00 | 0.7 | 1.5 | 17.7 | 5.9 | 0.002 | 0 |
| JPEG q50 | | 1.00 | 1.00 | 0.7 | 1.5 | 17.7 | 5.9 | 0.003 | 0 |
| 50 × 50, JPEG q75 | | 1.00 | 1.00 | 0.7 | 1.5 | 7.1 | 2.4 | 0.002 | 0 |

- Snapping was exact down to step / 2 tol = 1.2, so the rule in #39 (snap
  only when the step is wider than twice the tolerance) has a margin. It
  failed only at 0.6 (n = 200 × 200: a step narrower than the line), where
  the rule would not snap.
- Where the chance diagonal touches the curve, the reader adds corners
  (2.4 px off). They lie on the curve, and snapping removes them (100%
  exact).
- Before this spike, axes exactly 0–1 (the curve on the spines) failed
  completely. The reader now continues the line into the spine, but only
  when its ink actually runs into the spine. A thick line that merely ends
  near a spine is not continued.

**Not tested, and likely to matter for DTA papers:** several curves in one
plot (the reader takes the topmost run per column, so it reads the upper
envelope of all curves); markers drawn on the corners; tied scores
(diagonal segments); a curve that crosses below the chance diagonal while
the diagonal is drawn; smoothed (binormal) curves, which the empirical
declaration in #39 keeps out anyway.

## The book's Figure 11

Khadilkar et al. (2010), book p. 44, read in `figure11.py` (output in
`spikes/figure_reader/results/figure11.txt`). The page was rendered at 600
dpi. The embedded JPEG (1150 × 748 px, placed at 253 ppi) was also read
at its native pixels. Tick values read off the rendered page and typed as
the user would: x 200.0 and 900.0, y 20.0 and 90.0. Frame and all 8 + 8
ticks were found. The embedded JPEG first gave 16 x ticks, because ringing
leaves specks next to the spine. Ticks must now reach 2 px outward, and
both sources give 8 + 8.

- **The title inside the frame must be boxed out** (x 285–775, y 90.5–94
  in data units). Otherwise its letters read as 7 extra points and one
  extra overlap.
- With the title boxed out the reader sees **22 blobs**: 20 distinct
  markers and 2 overlap blobs, both of which are visibly doubled. A third
  doubled blob, at (866, 87), is only 1.24 times a marker's area. The reader
  counts it as one point. No area or shape rule can separate it.
- The book prints its first 4 digitised points. The reader's points differ
  from them by at most 0.8 in x and 0.25 in y. The tolerance is ±6.0 in x
  and ±0.82 in y.

| | paper (printed, via the book) | book's digitising, n = 25 | reader, distinct points (n = 20) | reader's 22 blobs + 3 hidden, best placement |
|---|---|---|---|---|
| median X (IQR), type 7 | 438 (354–555) | 441 (355–575) | 426.9 (347.9–545.2) | 437.9 (352.5–575.1) |
| median X (IQR), type 6 | | | 426.9 (338.6–565.2) | |
| median Y (IQR), type 7 | — | 49.2 (43.1–64.4) | 49.3 (37.3–60.7) | 49.1 (43.1–64.5) |
| Pearson r | 0.8 | 0.89 | 0.849 | 0.890 |

The last column places the 3 hidden points at blob centres: 2 more at
(866, 87.3), making the top-right blob hold three points, and 1 at
(334, 48.3). Under R's type 7 this reproduces every number the book gives,
each within the tolerance: its median and IQR of X, its median and IQR of
Y, and r. Putting the third hidden point on another blob below the median
instead does almost as well (r 0.890–0.895).
Type 6 does not reproduce the book's Q3 of 575 (it gives 601). The book
therefore most likely used type 7 (R's default, Excel's QUARTILE.INC).

So the reader reproduces the book's digitising within the measured error,
**once the hidden points are known**. The reader cannot know them. Over all
2,024 ways of placing 3 hidden points at the 22 blob centres:

- r ranges from **0.795 to 0.907**;
- among the 180 placements that give the book's median X and IQR within the
  tolerance, r ranges from 0.822 to 0.902.

Both the paper's printed r = 0.8 (read as [0.75, 0.85)) and the book's 0.89
lie in that range. The book's "would serve as a flag" therefore rests on
where hidden points sit, and the figure cannot show that. No slip in the
book was found here: its numbers are consistent with the figure. The known
"Figure 2" for Figure 12 slip is noted in #38 and not in the errata.

## Proposed thresholds and how the measurements fare

**Scatter (#38)**

| # | Proposed threshold | Measured | Pass? |
|---|---|---|---|
| S1 | Never more distinct points than drawn, with no unboxed text or legend inside the frame | 0 of 750 plots without in-frame text; 0 of 120 boxed-out re-reads (but 14–24 of 30 when the legend or title was not boxed out) | pass, if the user boxes out in-frame text |
| S2 | ≥ 99% of read markers within the stated tolerance (half a marker + half a pixel) | 100% in every condition | pass |
| S3 | When every point is read: r within ±0.02 at n ≥ 20; median and quartiles within the tolerance | r ≤ 0.002; median/quartiles ≤ 1.2 px against a tolerance of ≥ 2 px | pass |
| S4 | Distinct markers counted exactly when they do not touch | 100% of plots in 15 of 33 conditions. Every miss outside the unboxed text conditions was a pair whose nominal edges were 2–4 px apart, joined by anti-aliasing or JPEG blur and reported as an overlap | pass if "touch" means a gap under about 4 px (more on blurred images) |
| S5 | Every point visible (needed for a statistic to rest on the read points alone) | n = 10: 97% of plots; n = 25: 7–63%; n ≥ 50: 0%; Figure 11: no (22 of 25) | **fails** in most real cases |

**ROC (#39)**

| # | Proposed threshold | Measured | Pass? |
|---|---|---|---|
| R1 | Snapped corners give exactly the true 2×2 tables in ≥ 99% of plots whenever step ≥ 2 × tolerance | 100% in all 23 such conditions (690 plots), and also down to step = 1.2 × 2 tol | pass |
| R2 | AUC from the read corners within ±0.005; from snapped corners exact | ≤ 0.004 raw; 0 snapped wherever snapping applies | pass |
| R3 | Never snap when step < 2 × tolerance | n = 200 × 200 is the only failing condition, and the rule excludes it | pass (rule holds) |

## My reading (the decision is the user's)

**#39 ROC curves: go**, with the tolerance as the reader states it (half
the line width plus half a pixel, in data units) and #39's snapping rule
unchanged. Single empirical curves read reliably across resolution, JPEG,
gridlines, legends, a chance diagonal and axes exactly 0–1. Before building
on it, the first follow-up should handle several curves in one figure
(common in DTA papers): read one curve by colour, or inside a box the user
draws. Until then the check should run only on figures with one curve.

**#38 scatter statistics: go only in a narrowed form; no-go for an r flag
in general.** The reader's error is negligible. The problem is that a
figure hides points, and nothing in the image says where. Options for the
user:

1. *Narrow go:* run the statistics only when the reader sees exactly the
   reported n distinct markers and no overlap blob. The reader's error then
   gives r within ±0.002, far inside a printed r's rounding interval. This
   is rare at n ≥ 25 (S5).
2. *Bounds go:* when k points are hidden (k = n − distinct − blobs, so at
   least one per overlap blob), compute bounds over every placement of the
   hidden points. Medians and quartiles move by at most k ranks, so their
   bounds stay tight. Bounds on r are wide: 0.80–0.91 on Figure 11. A flag
   on r would rarely be possible, so the book's example would not be
   flagged.
3. *No-go* for #38 beyond the count (#37), if neither is worth building.

In every case the user must box out text and legends inside the frame
before the count can be trusted (S1).
