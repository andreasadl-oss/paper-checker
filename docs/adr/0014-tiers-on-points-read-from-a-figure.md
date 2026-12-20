# A tier may rest on points read from a figure, under a declared tolerance

Decided by the user on 2026-12-20 (the go decision on issue 36, after the
figure-reader spike, `docs/spikes/figure-reader.md`).

Until now every tier rested on printed numbers, read exactly or as
rounding intervals (ADR 0003). Two checks now take points read from a
figure: `roc-curve` (ROC corners, catalogue A5) and `scatter-stats`
(scatter-plot statistics, catalogue no. 26). A tier may rest on such
points on these terms:

- **A declared tolerance.** Each read point lies within a tolerance of
  the true one, per axis, in data units. The user declares it (a figure
  reader states it: half a marker or line width plus half a pixel), and
  the output shows it as declared, like the `declared` bounds of
  `sd-or-se`. A flag must hold for every point set within the tolerance.
- **Hidden points are bounded over every placement.** Overplotting hides
  points and nothing in the image says where. A mark (a distinct marker or
  an overlap blob) holds at least one point, never assumed more; the
  n − marks hidden points each lie under some mark: within the tolerance
  of a marker, or within an overlap blob's declared extent plus the
  tolerance (a blob of several markers reaches further than one). A
  statistic is flagged only when no placement fits it. Medians, quartiles
  and means are monotone in every value, so their bounds are exact.
- **r is a note only** (ADR 0013). r is not monotone in the points, and on
  the book's Figure 11 the hidden points alone move it from 0.80 to 0.91,
  too wide to flag. The note gives its range over placements of the hidden
  points at mark centres.
- **Calibration on real figures precedes any flag from an image.** The
  spike measured its reader on clean rendered plots, a best case. Before
  a flag rests on points that a figure reader (issue 64, the adapter)
  read from an image, it is calibrated on published figures with known
  data. Text and legends inside the plot area must be boxed out first (a
  missed box turns letters into markers); that step, whoever does it, a
  person or the LLM in the pipeline, falls under the release gate (ADR
  0007). Until then the checks take points from a person in manual mode.

## Considered Options

- **Signal only** (ADR 0005), calibrated on simulated digitising error.
  Rejected for medians, quartiles, means and ROC corners: their bounds
  are exact under the tolerance, so a flag is a proven impossibility at
  that tolerance, as a tier requires.
- **Assume an overlap blob holds two points.** Rejected: the spike found a
  "distinct" marker on Figure 11 that hides two more, so a flag would rest
  on a blob-size classification no rule can make.
- **Run only when every point is visible.** Rejected as too narrow: at
  n ≥ 25 most plots hide some points (the spike's S5).
