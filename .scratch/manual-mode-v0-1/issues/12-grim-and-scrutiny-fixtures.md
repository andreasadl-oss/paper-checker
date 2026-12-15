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

**Status:** done

- [x] One module, one public function, keyword arguments; mean as reported value, n and items as integers, integer-data declaration required; cites Heathers 2025 §4.4.1
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Exact rational arithmetic; exact halves never flag; truncation-only fit gives `UNUSUAL_ROUNDING`
- [x] Missing integer-data declaration → `NOT_CHECKABLE` with explanation
- [x] Evidence: the nearest achievable means either side of the reported value
- [x] At least one infeasible, feasible, not-checkable and unusual-rounding case each
- [x] Seeded property test: generated integer data, honest mean, conventional rounding, never `INFEASIBLE`
- [x] R script committed alongside a generated fixture of GRIM inputs and `scrutiny` results; a Python test asserts agreement (documented exceptions only where `scrutiny`'s rounding assumption differs, with the reason)
- [x] The fixture pattern (where the script and fixture live, how to regenerate) is documented for later checks to reuse
- [x] Fixtures use invented numbers, book examples or already-corrected papers only (ADR 0001)
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #7 updated

## Comments

Done. `checks/grim.py` (`grim`), tests in `tests/test_grim.py`, the
`scrutiny` agreement fixture in `tests/fixtures/scrutiny/` (`grim.R`,
`grim.csv`) checked by `tests/test_grim_scrutiny.py`, and the pattern in
`docs/scrutiny-fixtures.md`.

- `scrutiny` 1.0.0 changed `grim()`: `x` is numeric with `digits_x`, and
  `items_averaged` and `data_type` have no defaults (the book's
  `grim("3.51", n = 30)` no longer runs). The fixture asks for
  `rounding = "up_or_down"` and `"trunc"`, so all three tiers are
  cross-validated. All 610 rows agree; no exceptions were needed. The
  test also pins NOT_CHECKABLE to exactly n × items ≥ 10^decimals, and
  nine in ten fixture rows are drawn so that GRIM can test something.
- Decision taken here: when n × items ≥ 10^decimals, every printed mean is
  possible, so the result is NOT_CHECKABLE (nothing was tested), not
  FEASIBLE. `scrutiny` says TRUE there. This applies to the book's two
  one-decimal Bauer and Francis rows ("5.3", n = 20 and 23).
- Book examples: §4.4.1 pp. 21–22 and the start of §4.4.2 (p. 22), checked
  against the rendered pages; no slips.
