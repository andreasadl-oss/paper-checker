# 12: #7 GRIM (§4.4.1), plus the `scrutiny` agreement fixtures

**What to build:** A researcher can enter a mean, n and the number of
items of an integer-scored scale and learn whether the mean is possible.
GRIM refuses to run (returns `NOT_CHECKABLE` with an explanation) unless
the user declares the data integer-valued, so it is never applied to age,
BMI or lab values. This ticket also sets up the release-gate pattern for
cross-validation against R `scrutiny`: an R script, run offline, generates
inputs and `scrutiny`'s outputs into a committed fixture, and the Python
tests compare against that fixture without R installed. Available from
Python, as a `dtacheck` subcommand and as a TOML entry kind. Labelled
experimental.

**Blocked by:** 01 (tracer bullet).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; mean as reported value, n and items as integers, integer-data declaration required; cites Heathers 2025 §4.4.1
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Exact rational arithmetic; exact halves never flag; truncation-only fit gives `UNUSUAL_ROUNDING`
- [ ] Missing integer-data declaration → `NOT_CHECKABLE` with explanation
- [ ] Evidence: the nearest achievable means either side of the reported value
- [ ] At least one infeasible, feasible, not-checkable and unusual-rounding case each
- [ ] Seeded property test: generated integer data, honest mean, conventional rounding, never `INFEASIBLE`
- [ ] R script committed alongside a generated fixture of GRIM inputs and `scrutiny` results; a Python test asserts agreement (documented exceptions only where `scrutiny`'s rounding assumption differs, with the reason)
- [ ] The fixture pattern (where the script and fixture live, how to regenerate) is documented for later checks to reuse
- [ ] Fixtures use invented numbers, book examples or already-corrected papers only (ADR 0001)
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #7 updated
