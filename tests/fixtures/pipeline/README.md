# Runner fixtures

Invented (ADR 0010), for the pipeline runner's tests (issue #46,
`tests/test_runner.py`), next to `tests/fixtures/records/`.

| File | Case |
|---|---|
| `infeasible.json`, `infeasible.xml` | the README's infeasible 2×2 (n_pos 50, n_neg 40, sensitivity 87%, specificity 91.0%) as a paper, with a sensitivity CI; the specificity's second occurrence points to a paragraph that does not print it (one extraction failure, `absent`) |
| `no_document.json` | a record whose document (`PMC0000099`) is not in the papers directory |
| `variants.json`, `variants.xml` | the variant rule and agreement between occurrences (#63): six cohorts (n_pos 50, n_neg 40, specificity 90.0%) whose sensitivity is printed in Table 1 and again in the text: occurrences that agree after rounding (`86%` / `86.0`; and, in a second cohort, the specificity too: one call each), variants whose tiers differ (`86` / `87%`, which only touch at 86.5), a variant that is an input error (`86.0` / `0.86`, scale undecidable), variants that give the same tier (`86%` / `88.0`), and two fields that differ (`86.0` / `88%`, `90.0` / `92%`: occurrences differ) |
| `stated_scale.json` (document `../jats/stated_scale.xml`) | the stated percent scale (#66), one comparison per site: A, scale from the header cells, with a prevalence "0.8" under "Prevalence (%)" (below 1 under a stated percent: an input error); B, the sensitivity only, scale from the caption; C, none stated (the guess cannot read 86.0 and 0.8: an input error); D, "0.86" under "Sensitivity (%)" (an input error) that the text prints as "86%"; E, values only in the text (the guess) |
