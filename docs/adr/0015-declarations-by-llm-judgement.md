# Declarations may come from LLM judgement, outside the thesis core

Many checks run only on a **declaration** (`integer_data`, `binary_data`,
`mutually_exclusive`, participant-flow relations, bounds, `wald`, ...).
ADR 0002 lets the LLM only extract. Across about 1,000 papers, no person
can make every declaration by hand, so this narrows ADR 0002 for
declarations only.

Every declaration in the pipeline records its **declaration source**:

- **none**: the check needs no declaration;
- **rule**: fixed code derives it from extracted facts with provenance
  (e.g. "9 items scored 0–3" → `integer_data`); each rule has its own
  hand-worked tests;
- **judgement**: the LLM declares it, quoting the text it relied on,
  where no rule can.

The LLM still never decides a tier. The source travels with each result,
and a person verifies every flag, including the declaration behind it
(ADR 0002). Checks whose declaration comes from judgement are not thesis
core: the core is chosen among sources none and rule. Results resting on
judgement are reported apart, never pooled into the headline prevalence.

## Considered Options

- **Keep ADR 0002 strictly** (declaration checks in manual mode only):
  safest, but the pipeline then never runs GRIM, DEBIT and others.
- **Judgement-declared results counted in the core**: rejected. A wrong
  declaration (GRIM on age) flags honest data, which the core's guarantee
  forbids, and its error rate would need separate validation.
