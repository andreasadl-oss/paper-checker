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

**Status:** ready-for-agent

- [ ] Reported-value reading (decimals as claimed precision, percent vs proportion, leading-dot and minus forms, closed conventional-rounding interval, truncation interval) lives in one shared module; the 2×2 check uses it
- [ ] Every check result has a common part: tier, names of inputs actually tested, experimental flag, short explanation. The 2×2 result keeps its witness tables and witness count as check-specific evidence
- [ ] All existing 2×2 tests pass with only mechanical changes (imports, field names); behaviour is unchanged
- [ ] The book's §4.4.3 worked example is added as a 2×2 test, arithmetic written in a comment
- [ ] A single registry records, per check: name, one-line description, catalogue source / book section, thesis core or experimental. #1 is thesis core
- [ ] `dtacheck` console entry point; `dtacheck list` prints the registry (name, description, status)
- [ ] `dtacheck two-by-two` takes every input of the check as flags; per-check help names required and optional inputs and cites the book section
- [ ] `dtacheck run <file.toml>` reads many labelled entries for one paper (parsed with the standard library); values are strings so printed precision is kept; each result is shown with its label
- [ ] Human-readable text by default; JSON on request, carrying a schema version
- [ ] Exit codes: 0 = ran, no tier-1 result; 1 = at least one tier-1 result; 2 = input or usage error
- [ ] Any text output containing a tier-1 result ends with the "a reason to verify, not evidence of misconduct" wording and lists common innocent explanations (typo, wrong denominator, mislabelled metric)
- [ ] Experimental checks are labelled as such in every output (exercised with a test-only or stub registry entry if no experimental check exists yet)
- [ ] Incomplete or contradictory input gives a clear error message and exit code 2, never a traceback
- [ ] CLI tests call the entry point in-process with an argument list and assert on output and exit code; they cover flags, TOML, text, JSON + schema version, framing wording, experimental label, all three exit codes and bad input. They do not retest check logic
