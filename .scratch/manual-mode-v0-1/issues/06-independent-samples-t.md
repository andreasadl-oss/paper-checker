# 06: #6 Independent-samples t-test (§4.2.1)

**What to build:** A researcher can enter two groups' means, SDs and ns
and a reported t and/or p, and learn whether any standard reading
reproduces them. Student and Welch, one- and two-sided are all tried, and
the result is flagged only if none matches. The output shows which
variants were tried and which matched, and the recomputed range next to
the reported value. Available from Python, as a `dtacheck` subcommand and
as a TOML entry kind. Labelled experimental.

**Blocked by:** 05 (F-to-p and p-value groundwork).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; means/SDs/t/p as reported values, ns as integers; cites Heathers 2025 §4.2.1
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] Uses the shared interval and methods-tried machinery from 05; rounded means and SDs never cause a false flag
- [ ] For each variant (Student two-sided, Student one-sided, Welch two-sided, Welch one-sided) an example where only that variant matches
- [ ] Neither t nor p reported → `NOT_CHECKABLE`
- [ ] At least one infeasible, feasible and not-checkable case each; unusual-rounding cases where possible
- [ ] Seeded property test: two generated samples, honest t and p, conventional rounding at random precision, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #6 updated
