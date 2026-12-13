# 04: #9 SD bounded by range (§4.1.5)

**What to build:** A researcher can enter an SD, min, max and n and learn
whether the SD is larger than the largest sample SD any dataset with that
min, max and n could have. The bound is exact (largest possible sample SD,
including the n − 1 correction), not the "half the range" rule of thumb.
Every rounded input is treated as an interval. Available from Python, as
a `dtacheck` subcommand and as a TOML entry kind. Labelled experimental.

**Blocked by:** 01 (tracer bullet).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments, reported values as reported-value objects, n as integer; module, docs and tests cite Heathers 2025 §4.1.5
- [ ] Book's worked examples written first as tests, arithmetic in comments (including a case where "half the range" would wrongly flag but the exact bound does not)
- [ ] Exact rational arithmetic for the bound; widest min/max and smallest SD within their rounding intervals are used before flagging
- [ ] `INFEASIBLE` only if the smallest SD consistent with its rounding still exceeds the largest achievable bound; truncation-only fit gives `UNUSUAL_ROUNDING`
- [ ] Evidence shows the maximum achievable SD range next to the reported SD
- [ ] n < 2 or min > max → `NOT_CHECKABLE` or input error with explanation (decide, document, test)
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: SDs of real generated datasets, conventionally rounded, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #9 updated
