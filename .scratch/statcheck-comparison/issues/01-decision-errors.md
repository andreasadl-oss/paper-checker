# Decision errors: a p on the wrong side of significance

Status: needs-triage

statcheck reports a "decision error" (its "gross inconsistency") apart
from a plain mismatch: the reported p and the recomputed p fall on
different sides of the significance level (usually .05), so the paper's
conclusion may change, not only a digit. dtacheck flags the mismatch
(`statistic-to-p`, `f-to-p`, `z-or-q` and the t-test checks) but does not
say whether it crosses the threshold.

To decide: whether to add this, and how. Possibly as a note on a flagged
result (ADR 0013: notes are not tiers), with the level taken from the
paper or .05 by default, and one-sided readings in mind.

Background: the rest of an older "compare against statcheck" ticket
(branch `claude/gracious-brown-ro2fd4`, deleted 2026-12-18) was done by
ticket 28, which agrees with R `statcheck` on
`tests/fixtures/statcheck/statistic_to_p.csv`. This is the one point it
left out.
