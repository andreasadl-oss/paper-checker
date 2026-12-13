# 05: #18 F-to-p conversion (§4.2.4), plus the groundwork for every statistic-recomputation check

**What to build:** A researcher can enter an F statistic with its degrees
of freedom and a reported p (as printed: "= .032", "< .001", "= .000",
"n.s.") and learn whether the conversion is right. This is the simplest
recomputation check. It is used to build and prove the shared machinery
that the later recomputation checks (t, paired t, ANOVA, χ², regression,
Z/Q, CI, multiple testing) depend on:

- **p-value reading** in the reported-value module: inequalities ("< .001", "> 0.05"), "= .000" read as below half a unit, "n.s." read as p above the stated or conventional threshold;
- **rounded inputs as intervals**: a statistic is `INFEASIBLE` only if no input value within its rounding interval reproduces the reported value under any accepted rounding, with floating-point comparisons biased towards feasibility by a small tolerance;
- **methods-tried evidence**: which method variants were tried and which, if any, matched, plus the recomputed value range shown next to the reported value;
- **SciPy** as the one added runtime dependency, for distribution functions.

Available from Python, as a `dtacheck` subcommand and as a TOML entry
kind. Labelled experimental.

**Blocked by:** 01 (tracer bullet).

**Status:** ready-for-agent

- [ ] SciPy added as the only new runtime dependency; R remains absent from runtime and tests
- [ ] Reported-value module reads p-value forms "= .032", "< .001", "> 0.05", "= .000", "n.s." and returns the interval each claims. Direct tests only for forms no check exercises yet
- [ ] A shared, documented way for checks to take rounded inputs as intervals and compare a recomputed range with a reported interval, with a small tolerance biased towards feasibility
- [ ] A shared evidence shape for "methods tried / matched" and "recomputed range vs reported", reusable by later checks
- [ ] F→p check: one module, one public function; F as a reported value; df as integers; cites Heathers 2025 §4.2.4
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] `INFEASIBLE` only if no F within its rounding interval gives a p consistent with the reported p; truncation-only fit gives `UNUSUAL_ROUNDING`
- [ ] At least one infeasible, feasible and not-checkable case each; an example per p-value printed form
- [ ] Seeded property test: F and p computed honestly from generated data, conventionally rounded at random precision, never `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #18 updated
