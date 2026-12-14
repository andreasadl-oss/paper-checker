# 01: Tracer bullet: 2×2 check end to end through library, registry and `dtacheck` CLI

**What to build:** A researcher can check a paper's 2×2 metrics from the
command line, either with flags (`dtacheck two-by-two ...`) or from a TOML
file of labelled entries for one paper (`dtacheck run paper.toml`), and get
a tier with its evidence as text or JSON. `dtacheck list` shows what the
tool can do. Underneath, the existing 2×2 check (catalogue #1, Heathers
2025 §4.4.3) moves onto the shape every later check will use. That means
a shared reported-value module that is the only place printed numbers are
read, a common result part plus check-specific evidence, and a single
registry of checks that the CLI lists and dispatches from. The check's
behaviour does not change.

This ticket sets the pattern every later check ticket copies: one module
and one public function per check, a registry entry, a CLI subcommand, a
TOML entry kind, and in-process CLI tests.

**Blocked by:** None (can start immediately).

**Status:** done

- [x] Reported-value reading (decimals as claimed precision, percent vs proportion, leading-dot and minus forms, closed conventional-rounding interval, truncation interval) lives in one shared module; the 2×2 check uses it
- [x] Every check result has a common part: tier, names of inputs actually tested, experimental flag, short explanation. The 2×2 result keeps its witness tables and witness count as check-specific evidence
- [x] All existing 2×2 tests pass with only mechanical changes (imports, field names); behaviour is unchanged
- [x] The book's §4.4.3 worked example is added as a 2×2 test, arithmetic written in a comment
- [x] A single registry records, per check: name, one-line description, catalogue source / book section, thesis core or experimental. #1 is thesis core
- [x] `dtacheck` console entry point; `dtacheck list` prints the registry (name, description, status)
- [x] `dtacheck two-by-two` takes every input of the check as flags; per-check help names required and optional inputs and cites the book section
- [x] `dtacheck run <file.toml>` reads many labelled entries for one paper (parsed with the standard library); values are strings so printed precision is kept; each result is shown with its label
- [x] Human-readable text by default; JSON on request, carrying a schema version
- [x] Exit codes: 0 = ran, no tier-1 result; 1 = at least one tier-1 result; 2 = input or usage error
- [x] Any text output containing a tier-1 result ends with the "a reason to verify, not evidence of misconduct" wording and lists common innocent explanations (typo, wrong denominator, mislabelled metric)
- [x] Experimental checks are labelled as such in every output (exercised with a test-only or stub registry entry if no experimental check exists yet)
- [x] Incomplete or contradictory input gives a clear error message and exit code 2, never a traceback
- [x] CLI tests call the entry point in-process with an argument list and assert on output and exit code; they cover flags, TOML, text, JSON + schema version, framing wording, experimental label, all three exit codes and bad input. They do not retest check logic

## Comments

**2026-12-13 (agent):** Implemented everything except the book's §4.4.3
worked example. The book (Zenodo, forensicmetascience.com, doi.org) was not
reachable from the agent's environment, and the example must not be
invented, so that item needs someone with the book: add it to
`tests/test_contingency.py` with the arithmetic in a comment.

Decisions taken, open to review:
- Contradictory sample sizes (`n_pos + n_neg != n_total`) stay a tier-1
  INFEASIBLE result (exit 1), as before, because "behaviour is unchanged".
  They are an inconsistency in the paper's numbers, not in the user's input.
  Negative counts are now an input error (exit 2).
- Each check reads its experimental label from the registry, so picking the
  thesis core changes only `registry.py`. This is a read of a constant table,
  not mutable global state.
- JSON output also carries the framing wording (`framing`) when there is a
  tier-1 result (ADR 0010).
- Extras beyond the checklist: an optional top-level `paper` key in TOML, a
  `--label` flag, and a `--percent` flag / `percent = true` that reads values
  without a % sign as percentages. If any entry in a file has bad input, all
  the errors are reported and nothing runs.

**2026-12-14 (agent):** Added the book's §4.4.3 example (pp. 24-25,
fetched from Zenodo) to `tests/test_contingency.py`, arithmetic in the
comment. It maps onto the check as sensitivity 63.7% (well / intervention)
and specificity 55.1% (sick / control, the exact complement of 44.9%).
- Group sizes 91 / 89 given: one table, the book's (58, 33 / 40, 49).
- Only N = 180 given: two tables fit, 91 / 89 and 102 / 78. The book reaches
  the same two and keeps 91 / 89 on a randomisation argument the check does
  not make. The GRIM candidate list for 63.7% matches the book's exactly.
- At n = 80, 51/80 = 0.6375 exactly. The book would round it to 0.638; the
  check treats exact halves as conventional either way, as before.
- Book slips noted in the test comment, not acted on: its printed table
  swaps the WELL/SICK labels against its text, and it gives the control
  group for n = 102 as 79 (it is 78).

No change to the check itself. Merged to main and closed.
