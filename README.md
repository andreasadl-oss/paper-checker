# dtacheck

Consistency checks for the numbers reported in diagnostic-accuracy papers.

Given what a paper reports (sample sizes, sensitivity, specificity, PPV, …),
dtacheck asks whether those numbers can all be true at once. Some can't: if
50 patients had the condition, sensitivity can be 86% or 88% but never 87%.

A flag means the reported numbers are arithmetically impossible. That's
a reason to look closer, not evidence of misconduct. Typos and wrong
denominators produce exactly the same signal.

Status: early. One check (2×2 table reconstruction) is implemented and
tested. See [`docs/check-catalogue.md`](docs/check-catalogue.md) for the
plan, [`docs/adr/`](docs/adr/) for the decisions, and
[`GLOSSARY.md`](GLOSSARY.md) for the terms.

## Goals

The checks are deterministic, following forensic metascience (Heathers
2025). The project has two goals:

1. **Public tool.** First release: **manual mode** (a person enters what
   a paper reports, and the checks return a tier). Long-term goal: a full
   **pipeline** that any paper can be run through.
2. **MSc Statistics thesis** (stat.de, Berlin). The thesis covers a core
   set of checks, validated end to end through the pipeline.

## Design

```
adapters/  -> raw paper (JATS XML now, PDF later) to a normalised document
extract/   -> LLM maps document to schema, with provenance for every value
schema/    -> the shared structured paper format (the only thing checks see)
checks/    -> one module per catalogue check, pure functions, no I/O
corpus/    -> Europe PMC / PMC OA queries, download, caching
validation/-> hand labels, planted errors, inter-rater agreement (κ)
analysis/  -> prevalence (misclassification-corrected), detectability
```

Checks never see raw papers or call an LLM. A new input format is a new
adapter, and nothing downstream changes.

## Try it

```bash
pip install -e ".[dev]"
pytest
```

```python
from dtacheck.checks.contingency import Reported, check_two_by_two

r = check_two_by_two(
    n_pos=50, n_neg=40,
    sensitivity=Reported("87", percent=True),
    specificity=Reported("91", percent=True),
)
print(r.tier)  # Tier.INFEASIBLE
```

## Credits

The checks follow the techniques collected in Heathers, J. (2025),
*An Introduction to Forensic Metascience*,
https://doi.org/10.5281/zenodo.14871843.
