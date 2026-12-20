# Runner fixtures

Invented (ADR 0010), for the pipeline runner's tests (issue #46,
`tests/test_runner.py`), next to `tests/fixtures/records/`.

| File | Case |
|---|---|
| `infeasible.json`, `infeasible.xml` | the README's infeasible 2×2 (n_pos 50, n_neg 40, sensitivity 87%, specificity 91.0%) as a paper, with a sensitivity CI; the specificity's second occurrence points to a paragraph that does not print it (one extraction failure, `absent`) |
| `no_document.json` | a record whose document (`PMC0000099`) is not in the papers directory |
| `variants.json`, `variants.xml` | the variant rule: four cohorts (n_pos 50, n_neg 40, specificity 90.0%) whose sensitivity is printed in Table 1 and again in the text: variants that agree (`86%` / `86.0`), tiers that differ (`86` / `87%`), a variant that is an input error (`86.0` / `0.86`), and two fields that differ (occurrences differ) |
