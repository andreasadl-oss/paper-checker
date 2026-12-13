# 03: #2 Participant-flow reconciliation (§4.1.3)

**What to build:** A researcher can enter named counts from a paper's
participant flow (enrolled, excluded for each reason, analysed, n_pos /
n_neg, …), together with the relations that should hold between them
(parts that add up to a total). They learn whether the flow reconciles
and, if not, which relation fails and by how much. Available from Python,
as a `dtacheck` subcommand and as a TOML entry kind (in practice the TOML
form is the main one, since a flow has many counts). Labelled
experimental.

**Blocked by:** 01 (tracer bullet).

**Status:** ready-for-agent

- [ ] One module, one public function, keyword arguments; counts are integers; relations are declared by the user, never guessed; module, docs and tests cite Heathers 2025 §4.1.3
- [ ] Book's worked examples written first as tests, arithmetic in comments
- [ ] `INFEASIBLE` when any declared relation fails; evidence names every failing relation and its gap (signed difference)
- [ ] A relation that names a count which was not supplied is a clear input error (exit 2 in the CLI), not a pass
- [ ] No relations declared → `NOT_CHECKABLE` with explanation
- [ ] At least one infeasible, feasible and not-checkable case each
- [ ] Seeded property test: flows generated from consistent true counts never return `INFEASIBLE`
- [ ] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [ ] Catalogue status for #2 updated
