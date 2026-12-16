# 13: #4 GRIM on percentages / reconstructing prevalence (§4.4.2)

**What to build:** A researcher can enter a percentage and a sample size
and learn whether any whole count produces that percentage. If they leave
out the sample size, they get the set of sample sizes up to a limit they
set that could produce it, so they can infer the denominator. Available
from Python, as a `dtacheck` subcommand and as a TOML entry kind.
Labelled experimental.

**Blocked by:** 12 (GRIM and `scrutiny` fixtures).

**Status:** done

- [x] One module, one public function, keyword arguments; percentage as reported value; n or an upper bound for n as integer; cites Heathers 2025 §4.4.2
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] Known n: `INFEASIBLE` only if no whole count fits under conventional rounding; truncation-only fit gives `UNUSUAL_ROUNDING`; evidence lists the fitting counts
- [x] Unknown n: evidence lists the feasible ns up to the bound; empty set → `INFEASIBLE`; missing bound → input error
- [x] At least one infeasible, feasible, not-checkable and unusual-rounding case each
- [x] Seeded property test: random count and n, honest percentage, conventional rounding, never `INFEASIBLE`
- [x] `scrutiny` agreement fixture (GRIM with percentages) following the pattern from 12
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #4 updated

## Comments

Done. `checks/grim_percentage.py` (`check_grim_percentage`, registry name
`grim-percentage`), tests in `tests/test_grim_percentage.py`, the
`scrutiny` fixture `tests/fixtures/scrutiny/grim_percentage.{R,csv}` checked
by `tests/test_grim_percentage_scrutiny.py`.

- Book: §4.4.2 pp. 23–24 (Ballot et al. 1989), checked against the rendered
  pages. Every `grim("0.491", n)` verdict and all three lists of n up to 161
  agree; no slips.
- `scrutiny` 1.0.0 replaced `percent = TRUE` with
  `x_meaning = "percentage"`. All 1,101 rows agree, every tier, with rows
  on both sides of the NOT_CHECKABLE boundary (n = 10^decimals); no
  exceptions.
- Decisions taken here, for review:
  - A `binary_data` declaration guards the scope, as `integer_data` does
    for GRIM (spec: "Declarations that guard the scope"). Without it the
    result is NOT_CHECKABLE: a mean percentage, a percent change or a
    weighted or imputed share is not a count out of n. Input errors are
    still raised first. (Maintainer: "same as grim".)
  - With max_n, the search is NOT_CHECKABLE once max_n × unit ≥ 1 (that n
    always fits; ADR 0012). The n are still listed for inferring the
    denominator. "49%" with max_n = 150 is NOT_CHECKABLE though n ≤ 34 are
    ruled out. Maintainer confirmed.
  - max_n is capped at 100,000.
  - Accepts a proportion (".491", as the book enters it); a bare number
    above 1 is an input error suggesting "%".
  - Counts and n that fit only if truncated are listed apart
    (`counts_if_truncated`, `ns_if_truncated`).
  - The CLI text output now skips evidence fields that are empty text (for
    every check); JSON keeps them.
- Review follow-up: `_fitting` here and `_has_multiple` in `grim.py` share
  the interval-membership logic; added to ticket 24.
