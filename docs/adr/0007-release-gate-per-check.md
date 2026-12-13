# Release gate per check

Every check needs hand-worked examples as unit tests, plus `scrutiny`
agreement where they overlap. The pipeline additionally needs ≥ 95%
extraction accuracy, measured on **held-out** hand-verified papers, never
on the pilot papers used for development. The same held-out set feeds the
misclassification correction behind the prevalence estimate (ADR-0004).
Planted-error detection joins the gate later: a check must catch errors
deliberately planted into otherwise consistent reported values.
