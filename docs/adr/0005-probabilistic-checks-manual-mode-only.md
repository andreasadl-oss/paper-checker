# Probabilistic checks: manual mode only, as signals

Probabilistic checks (RIVETS, Carlisle-type) go into manual mode only,
never into the pipeline or the thesis (where they are outlook). Conditions:

- they return a *signal*, never a tier, and signals must not share wording
  with tiers;
- they are always labelled experimental;
- each has a calibration test on simulated data;
- checks that need a particular study design refuse to run outside it
  (Carlisle-type tests are invalid for case-control designs);
- they are built after the deterministic checks and the pipeline; any that
  are hard to calibrate wait for a later release.
