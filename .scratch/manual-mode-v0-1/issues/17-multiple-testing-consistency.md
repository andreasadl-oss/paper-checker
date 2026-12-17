# 17: A2 Multiple-testing consistency

**What to build:** A researcher can enter a set of raw p-values and their
adjusted values (as printed) and learn two things: whether every adjusted
value is at least its raw value, and whether a Benjamini–Hochberg
recomputation from the raw values matches the reported adjusted values.
Available from Python, as a `dtacheck` subcommand and as a TOML entry
kind. Labelled experimental (DTA addition; not in the book).

**Blocked by:** 05 (F-to-p and p-value groundwork: p-value reading, interval comparison).

**Status:** done

- [x] One module, one public function, keyword arguments; p-values as reported values including "< .001" forms
- [x] Hand-worked examples written first as tests, arithmetic in comments
- [x] Adjusted < raw is `INFEASIBLE` only if it holds for every value within both rounding intervals; evidence names the offending pair
- [x] BH recomputation over the raw intervals; `INFEASIBLE` only if no raw values within their intervals give adjusted values within the reported intervals; evidence shows the recomputed range per value
- [x] Mismatched list lengths → input error; fewer than two tests → `NOT_CHECKABLE`
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: random raw p, honest BH adjustment, conventional rounding, never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for A2 updated

## Comments

Implemented in `checks/multiple_testing.py` (`multiple-testing`). One
departure from the ticket text: the BH recomputation runs only when the
values are declared BH over the whole family (`benjamini_hochberg`), as
GRIM needs `integer_data`. Without it, honest Bonferroni or Holm values,
Storey q-values (smaller than BH when π0 < 1) and families shown in part
would be flagged. Adjusted ≥ raw is always tested. Each BH value is
compared with its own range; a family that fits value by value but not
jointly is not flagged (documented in the module, README and catalogue).

Review fixes: without the declaration, a family whose raw values may all be
0 ("< .001") is NOT_CHECKABLE (ADR 0012); a value that fits only if
truncated also shows its range under truncation; a property test covers
honest Bonferroni and Holm values undeclared. Without the declaration the
result rests on adjusted ≥ raw alone; only the explanation says BH was not
tested (`inputs_tested` is the same), unlike the NOT_CHECKABLE of other
declarations, because adjusted ≥ raw needs no declaration.
