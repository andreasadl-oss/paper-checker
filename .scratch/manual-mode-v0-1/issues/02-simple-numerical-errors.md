# 02: #3 Simple numerical errors: percentage sums and five-number-summary order (§4.1.1–4.1.2)

**What to build:** A researcher can enter the percentages of mutually
exclusive categories and learn whether they could sum to 100% given how
each was rounded. They can also enter a reported min, Q1, median, Q3 and
max (any subset) and learn whether they are in order. The percentage-sum
check runs only when the user declares the categories mutually exclusive.
Without that declaration it returns `NOT_CHECKABLE` and says why, so
multi-response items are never flagged. Available from Python, as a
`dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 01 (tracer bullet).

**Status:** ready-for-human

- [x] One module, one public function (or one per sub-check if the registry treats them as two checks), keyword arguments, reported values as reported-value objects; module, docs and tests cite Heathers 2025 §4.1.1–4.1.2
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [x] Percentage sum: `INFEASIBLE` only if no values within each category's conventional-rounding interval sum to exactly 100%; exact halves never flag; truncation-only fit gives `UNUSUAL_ROUNDING`
- [x] Missing mutual-exclusivity declaration → `NOT_CHECKABLE` with explanation
- [x] Order check: tests only the values supplied; fewer than two values → `NOT_CHECKABLE`; ties are allowed
- [x] Evidence shows the achievable sum range next to 100% (sums) or the out-of-order pair (order)
- [x] At least one infeasible, feasible and not-checkable case each; unusual-rounding cases where possible
- [x] Seeded property test: honestly computed, conventionally rounded inputs at random precision are never `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #3 updated

## Comments

Implemented in `src/dtacheck/checks/simple_errors.py` as two registry
checks, `percentage-sum` (§4.1.1) and `summary-order` (§4.1.2), one public
function each. The book could not be reached from the build environment,
so the hand examples are invented; the book's own worked examples for
§4.1.1–4.1.2 still need adding as tests (noted in the catalogue).

The `mutually_exclusive` declaration is documented as "every participant
is in exactly one listed category", i.e. exclusive *and* exhaustive, since
a missing category breaks the 100% target just as overlap does.
