# 18: Manual mode v0.1.0: version, README and catalogue

**What to build:** Manual mode is ready to hand to a researcher. The
package version is 0.1.0. The README explains manual-mode usage for the
library and the CLI, including the framing ("a reason to verify, not
evidence of misconduct") and which checks are thesis core and which are
experimental. The check catalogue matches what shipped. Publishing to a
public remote or to PyPI is **not** part of this ticket: it waits for
clearance of early release and for the licence to be confirmed.

**Blocked by:** 01–17, 28 (t, χ², r against p) and 29 (SD or SE from bounds), added 2026-12-17 at the user's request; 20 (r×c Fisher) and 21 (notes and run summary), added the same day at the user's request.

**Status:** ready-for-agent

- [ ] Package version is 0.1.0
- [ ] README: installing, `dtacheck list`, a single-check example with flags, a `dtacheck run` example with a TOML file, JSON output and exit codes, and a Python example with the shared calling style
- [ ] README states the no-false-flag guarantee and the framing wording, and explains thesis core vs experimental
- [ ] Every check in this spec (including #10 and #16, tickets 28 and 29) shows `impl` (or later) in the check catalogue; none is marked `gated` unless it passed the full release gate
- [ ] Every public test fixture comes from the book, invented numbers or already-corrected papers (ADR 0001); audited and noted in the ticket's comments
- [ ] Full test suite passes without R installed
