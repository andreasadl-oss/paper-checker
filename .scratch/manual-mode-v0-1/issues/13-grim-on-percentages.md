# 13: #4 GRIM on percentages / reconstructing prevalence (§4.4.2)

**What to build:** A researcher can enter a percentage and a sample size
and learn whether any whole count produces that percentage. If they leave
out the sample size, they get the set of sample sizes up to a limit they
set that could produce it, so they can infer the denominator. Available
from Python, as a `dtacheck` subcommand and as a TOML entry kind.
Labelled experimental.

**Blocked by:** 12 (GRIM and `scrutiny` fixtures).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; percentage as reported value; n or an upper bound for n as integer; cites Heathers 2025 §4.4.2
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Known n: `INFEASIBLE` only if no whole count fits under conventional rounding; truncation-only fit gives `UNUSUAL_ROUNDING`; evidence lists the fitting counts
- [ ] Unknown n: evidence lists the feasible ns up to the bound; empty set → `INFEASIBLE`; missing bound → input error
- [ ] At least one infeasible, feasible, not-checkable and unusual-rounding case each
- [ ] Seeded property test: random count and n, honest percentage, conventional rounding, never `INFEASIBLE`
- [ ] `scrutiny` agreement fixture (GRIM with percentages) following the pattern from 12
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #4 updated
