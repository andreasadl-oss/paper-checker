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

**Status:** done

- [x] One module, one public function, keyword arguments; counts are integers; relations are declared by the user, never guessed; module, docs and tests cite Heathers 2025 §4.1.3
- [x] Book's worked examples written first as tests, arithmetic in comments
- [x] `INFEASIBLE` when any declared relation fails; evidence names every failing relation and its gap (signed difference)
- [x] A relation that names a count which was not supplied is a clear input error (exit 2 in the CLI), not a pass
- [x] No relations declared → `NOT_CHECKABLE` with explanation
- [x] At least one infeasible, feasible and not-checkable case each
- [x] Seeded property test: flows generated from consistent true counts never return `INFEASIBLE`
- [x] Registry entry (experimental), CLI subcommand with help, TOML entry kind, one in-process CLI test
- [x] Catalogue status for #2 updated

## Comments

**2026-12-14 (agent):** Implemented. Ready for human review.

The book was reachable this time (the Zenodo PDF), so the tests start from
its §4.1.3 worked example: Ballot et al. (1989). The enrolment and dropout
relations reconcile (984 = 45 + 939, 939 = 672 + 267, 267 = 129 + 115 + 23),
and the four Table 4 breakdowns of n = 139 fail by +7, +16, +14 and +13.
The book's margin note writes "129+117+23 = 267" where the paper says 115
refused. The 117 version is used as a failing case (gap +2).

Decisions taken, open to review:
- Gap sign follows the book: gap = (sum of parts) − total. Positive means the
  parts add up to more than the total, negative that some participants are
  unaccounted for.
- Relations are written "total = part + part + ..." (free spacing) or as
  `Relation` objects. A relation with one part ("a = b") is allowed, so that
  two places in the paper that should agree can be compared.
- Input errors (exit 2): a relation naming a count that was not given, a
  malformed relation, a count named twice in one relation, negative or
  non-whole counts, a bare string instead of a list of relations.
- Only sum relations, no differences ("analysed = enrolled − excluded" is
  written "enrolled = excluded + analysed").
- Tiers: INFEASIBLE / FEASIBLE / NOT_CHECKABLE only. Counts are exact, so
  there is no unusual-rounding tier.
- Evidence: `failing` (every failing relation with parts_sum, total_count, gap) and
  `holding` (every relation that holds). `inputs_tested` are the counts named
  in relations, not unused counts.
- CLI: `--counts NAME=N ...` and `--relations "..." ...`. In TOML these are a
  `counts` table and a `relations` list. The registry gained two input kinds
  (`named-counts`, `relations`). `--percent` is now offered only for checks
  that take printed values.
- Text output still shows at most five items per evidence list. JSON has
  them all. A flow with more than five failing relations shows "... and N
  more" in text.

**2026-12-14 (agent, after review):** Standards and spec reviews found no
missing requirement and no hard breach of a standard. Fixed: the test notes
that 939 is the analyst's inference rather than a printed count; free-spacing
relations are now tested through the public function; `Gap.total` was renamed
`total_count`. Not changed, for a later ticket: the CLI now branches on input
kind in several places (a per-kind table would gather it); whole-number
validation exists in both `cli.py` and the check modules; help lists counts
and relations under "Optional inputs" (the "Needs:" line gives the real
requirement).

**2026-12-14 (agent):** Merged to main together with ticket 02 and closed.
In the merge, `--percent` is offered for checks with `reported` or
`reported_list` inputs.
