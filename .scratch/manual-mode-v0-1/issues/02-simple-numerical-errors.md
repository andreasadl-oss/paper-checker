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

**Status:** ready-for-agent

- [ ] One module, one public function (or one per sub-check if the registry treats them as two checks), keyword arguments, reported values as reported-value objects; module, docs and tests cite Heathers 2025 §4.1.1–4.1.2
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Percentage sum: `INFEASIBLE` only if no values within each category's conventional-rounding interval sum to exactly 100%; exact halves never flag; truncation-only fit gives `UNUSUAL_ROUNDING`
- [ ] Missing mutual-exclusivity declaration → `NOT_CHECKABLE` with explanation
- [ ] Order check: tests only the values supplied; fewer than two values → `NOT_CHECKABLE`; ties are allowed
- [ ] Evidence shows the achievable sum range next to 100% (sums) or the out-of-order pair (order)
- [ ] At least one infeasible, feasible and not-checkable case each; unusual-rounding cases where possible
- [ ] Seeded property test: honestly computed, conventionally rounded inputs at random precision are never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #3 updated
