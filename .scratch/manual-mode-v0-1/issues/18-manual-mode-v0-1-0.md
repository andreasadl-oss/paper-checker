# 18: Manual mode v0.1.0: version, README and catalogue

**What to build:** Manual mode is ready to hand to a researcher. The
package version is 0.1.0. The README explains manual-mode usage for the
library and the CLI, including the framing ("a reason to verify, not
evidence of misconduct") and which checks are thesis core and which are
experimental. The check catalogue matches what shipped. Publishing to a
public remote or to PyPI is **not** part of this ticket: it waits for
clearance of early release and for the licence to be confirmed.

**Blocked by:** 01–17, 28 (t, χ², r against p) and 29 (SD or SE from bounds), added 2026-12-17 at the user's request; 20 (r×c Fisher) and 21 (notes and run summary), added the same day at the user's request.

**Status:** needs-info (all built; one fixture, R's `Job` table, awaits the user's confirmation under ADR 0010: see Comments)

- [x] Package version is 0.1.0
- [x] README: installing, `dtacheck list`, a single-check example with flags, a `dtacheck run` example with a TOML file, JSON output and exit codes, and a Python example with the shared calling style
- [x] README states the no-false-flag guarantee and the framing wording, and explains thesis core vs experimental
- [x] Every check in this spec (including #10 and #16, tickets 28 and 29) shows `impl` (or later) in the check catalogue; none is marked `gated` unless it passed the full release gate
- [ ] Every public test fixture comes from the book, invented numbers or already-corrected papers (ADR 0001); audited and noted in the ticket's comments (audited; open until the user confirms the `Job` table, or it is replaced with an invented table above the enumeration cap)
- [x] Full test suite passes without R installed

## Comments

**2026-12-18, implementation.**

- Version 0.1.0 in `pyproject.toml` and in the `dtacheck` entry of
  `uv.lock` (edited by hand: uv is not installed here, and nothing else
  in the lock changes). `pip install .` into a fresh venv installs
  0.1.0 and the `dtacheck` console command runs.
- README reorganised around manual mode: what a flag means (guarantee,
  framing, tiers, notes), installing, thesis core vs experimental, a
  table of the 21 checks, the command line (`list`, one check with its
  output, an example for every check, `run` with a TOML file and its
  output and summary, JSON, exit codes), Python, then the existing
  per-check reading rules, Goals, Design and Credits.
  `tests/test_readme.py` runs every `dtacheck` command, TOML block and
  Python block in the README, and requires a command-line example for
  every registered check (it caught that `participant-flow` had none).
- Catalogue: all 21 checks in the registry are `impl`, none `gated`.
  #16 added to the build order (step 10b); the "skipped" line no longer
  lists §4.3. #11 (STALT) stays `todo`: out of this spec (ticket 30).
- Full suite: 5652 passed, Rscript not on PATH.

**Fixture audit (ADR 0001, ADR 0010).** Every test file and fixture was
checked for named sources:

- Book examples (each found in `docs/book/`'s text): Ballot et al. (1989),
  Gino and Moore (2007), Afsharpour et al. (2019), Regnerus (2012),
  Bauer and Francis (2021), Zhong and Liljenquist (2006), Fujii and Shiga
  (2005, retracted), Cheng et al. (2009), Khadilkar et al. (2024),
  Alalfy et al. (2018), Heydendael et al. (2003), the book's §4.2.2
  worked example, its §4.3 statcheck output and Figure 9 (scrutiny's own
  `pigs3` data). Jané et al. (2024), in `test_paired_t.py`'s docstring,
  is cited by the book for the method, not used as data.
- R fixtures (`tests/fixtures/scrutiny/*.csv`, `tests/fixtures/statcheck/*.csv`):
  every row's `source` column is either a book page or `invented: ...`,
  matching each generating script's header.
- All other examples (sens-spec-ci, regression, odds-ratio-ci, z-or-q,
  multiple-testing, the CLI tests, the 2×2 hand examples) are invented.
- One item outside the three literal categories: `test_chi_squared.py`
  uses R's `?fisher.test` example table `Job` (Agresti's textbook
  income × job-satisfaction data) to test the enumeration cap. It is
  textbook example data shipped with R, not a paper found during this
  project, and the test claims nothing about any paper, so ADR 0010's
  concern (results on specific papers) does not apply. Flagged here for
  the user to confirm.

Not done (out of scope): publishing to a public remote or PyPI.
