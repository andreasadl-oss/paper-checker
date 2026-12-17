# Spec: Manual mode v0.1

Status: ready-for-agent

Decisions this spec follows: docs/adr/0001-public-tool-alongside-thesis.md
(scope, release gate, public-fixture rules). Terms: GLOSSARY.md (manual
mode, check, tier, reported value, witness, signal, thesis core).

## Problem Statement

A researcher reading a diagnostic-accuracy paper, or any paper that
reports summary statistics, wants to know whether the printed numbers can
all be true at once. Today that means working through the arithmetic by
hand or putting together several tools. GRIM calculators, R `scrutiny` and
statcheck each cover part of the job, none of them knows about
diagnostic-accuracy metrics, and none treats the printed number of
decimals as the precision the authors claimed. Doing it by hand is slow
and error-prone. And when the arithmetic doesn't work, it's easy to
misread the result as evidence of misconduct rather than a reason to
look more closely.

dtacheck currently has one check (2×2 table reconstruction), with a
result type specific to that check and no command-line interface.

## Solution

A pip-installable Python library and a `dtacheck` command-line tool. The
user types in what a paper reports and gets back a **tier** for each
check, together with the evidence behind it. Every deterministic check in
the check catalogue that can prove impossibility is included. Each check
is a deep module: one public function, which takes reported values
exactly as printed and returns a result for that check. The result has a
small common part (tier, the inputs checked, experimental label) and
evidence specific to the check (witness tables, recomputed statistics,
feasible sample sizes, the variants tried).

The one guarantee that matters most: **a check never flags numbers that
were computed honestly and rounded in any conventional way.** A tier-1
result means "no reading of these numbers under any accepted rounding or
method variant fits". The output says it is a reason to verify, not
evidence of misconduct.

Checks outside the thesis core are labelled experimental in every output.

## User Stories

1. As a metascience researcher, I want to enter a paper's sample sizes and reported sensitivity/specificity, so that I learn whether any whole-number 2×2 table produces them.
2. As a metascience researcher, I want to enter PPV, NPV, accuracy and prevalence alongside sensitivity and specificity, so that I learn whether the metrics are consistent with each other, not just one at a time.
3. As a metascience researcher, I want to enter values exactly as printed ("87", "87.0", "0.87", "87%"), so that the precision the authors claimed is respected.
4. As a metascience researcher, I want "87" and "87.0" to be treated as different claims, so that a value reported with more decimals is tested more strictly.
5. As a metascience researcher, I want exact halves (e.g. 12.5% shown as 12% or 13%) to count as consistent, so that rounding-convention differences never produce a flag.
6. As a metascience researcher, I want values that only fit if they were truncated rather than rounded to be reported as a separate, lower tier, so that unusual rounding is not confused with impossibility.
7. As a metascience researcher, I want to supply only the total sample size when the group sizes are unknown, so that every possible split is tried before anything is flagged.
8. As a metascience researcher, I want to see one or more witness tables when the numbers are feasible, so that I can see how the reported values could have come about.
9. As a metascience researcher, I want to see how many tables fit, so that I can judge how strongly the reported values constrain the data.
10. As a metascience researcher, I want a reported 95% CI for sensitivity or specificity checked against Wald, Wilson and Clopper–Pearson intervals from every feasible table, so that I learn whether any standard method reproduces it. (Ticket 14 added a fourth method, Wilson with continuity correction, as R's `prop.test` and VassarStats print it; agreed with the maintainer.)
11. As a metascience researcher, I want a CI flagged only if no standard method reproduces it, so that a paper using an unusual but valid method isn't flagged.
12. As a metascience researcher, I want to enter a percentage and a sample size and learn whether any whole count produces that percentage (GRIM on percentages), so that I can check demographics tables.
13. As a metascience researcher, I want to enter a percentage without a sample size and get the set of sample sizes (up to a limit I set) that could produce it, so that I can infer the denominator.
14. As a metascience researcher, I want to enter the percentages of mutually exclusive categories and learn whether they could sum to 100% given their rounding, so that I can catch broken breakdowns.
15. As a metascience researcher, I want a percentage-sum check to require me to say that the categories are mutually exclusive, so that multi-response items, which can sum to more than 100%, are never flagged.
16. As a metascience researcher, I want reported min, Q1, median, Q3 and max checked for order, so that I can catch summaries that contradict each other.
17. As a metascience researcher, I want to enter enrolment, exclusion and analysis counts with how they relate (parts that should add up to a total), so that I learn whether the participant flow reconciles.
18. As a metascience researcher, I want to see which relation in the participant flow fails and by how much, so that I know where to look in the paper.
19. As a metascience researcher, I want to enter a mean, n and the number of items in an integer-scored scale and learn whether the mean is possible (GRIM), so that I can check questionnaire scores.
20. As a metascience researcher, I want GRIM to refuse to run unless I declare the data are integer-valued, so that I'm never misled on continuous measures like age or lab values.
21. As a metascience researcher, I want to enter a mean, SD and n for integer data and learn whether the SD is possible (GRIMMER), so that I can check the SD as well as the mean.
22. As a metascience researcher, I want to enter an SD, min, max and n and learn whether the SD exceeds the largest SD those bounds allow, so that I can catch impossible spreads.
23. As a metascience researcher, I want to enter the mean and SD of a binary variable with n and learn whether they are compatible (DEBIT), so that I can check binary covariates reported as mean (SD).
24. As a metascience researcher, I want to enter a 2×2 or r×c table of counts and a reported χ² or p, and have Pearson, Yates-corrected and Fisher's exact results all tried, so that the result is flagged only if none matches.
25. As a metascience researcher, I want to enter two groups' means, SDs and ns and a reported t or p, and have Student and Welch, one- and two-sided all tried, so that the result is flagged only if none matches.
26. As a metascience researcher, I want to enter paired-sample summaries with a reported t and learn the correlation they imply, so that I can see when that correlation would have to lie outside [-1, 1].
27. As a metascience researcher, I want to enter group means, SDs and ns and a reported F or p for a one-way ANOVA, so that I learn whether they agree.
28. As a metascience researcher, I want to enter an F statistic with its degrees of freedom and a reported p, so that I learn whether the conversion is right (two-way ANOVAs and others).
29. As a metascience researcher, I want to enter a Z or Q statistic and a reported p, so that I can check tests such as AUC comparisons.
30. As a metascience researcher, I want to enter a regression coefficient, SE, test statistic and p and learn whether they agree, so that I can check regression tables.
31. As a metascience researcher, I want an odds ratio with its CI checked for symmetry on the log scale, and both the OR and log-OR readings tried, so that mixed reporting is never flagged.
32. As a metascience researcher, I want to enter raw and adjusted p-values and learn whether adjusted values are never below raw ones and whether a Benjamini–Hochberg recomputation matches, so that I can check multiple-testing corrections.
33. As a metascience researcher, I want p-values written as "< .001", "p = .000" or "n.s." to be read as the claims they make, so that I don't have to convert them by hand.
34. As a metascience researcher, I want every input that was itself rounded to be treated as a range, so that rounded means and SDs never cause false flags in recomputed statistics.
35. As a metascience researcher, I want to see which method variants were tried and which, if any, matched, so that I can explain the result to someone else.
36. As a metascience researcher, I want the recomputed value range shown next to the reported value, so that I can see how far off an infeasible number is.
37. As a metascience researcher, I want to run one check from the command line with flags, so that I can test a single number quickly.
38. As a metascience researcher, I want to write all the values from one paper into a single input file and check them in one run, so that I can audit a whole paper and keep a record of what I entered.
39. As a metascience researcher, I want the input file in a format that's easy to write by hand, so that I don't need a programming language to use the tool.
40. As a metascience researcher, I want to label each entry in an input file (e.g. "Table 2, row 3"), so that the results point back to the right place in the paper.
41. As a metascience researcher, I want human-readable output by default, so that I can read the results in a terminal.
42. As a metascience researcher, I want JSON output with a versioned, stable shape, so that I can process results in my own scripts.
43. As a metascience researcher, I want the exit code to show whether any tier-1 result was found, so that I can use the tool in scripts.
44. As a metascience researcher, I want a clear error message, not a crash, when my input is incomplete or contradictory, so that I can fix it.
45. As a metascience researcher, I want a check to report "not checkable" when the inputs can't test anything, so that a missing input is never mistaken for a pass.
46. As a metascience researcher, I want to call every check from Python with the same calling style, so that I can use dtacheck inside my own analyses.
47. As a metascience researcher, I want every check's result to share the same common fields, so that I can tabulate results across checks.
48. As a metascience researcher, I want each check's evidence to be specific to that check, so that I see what is relevant, not a generic blob.
49. As a metascience researcher, I want checks outside the thesis core labelled experimental, so that I know which ones have been validated end to end.
50. As a metascience researcher, I want to list the available checks with a one-line description and their status (thesis core or experimental), so that I know what the tool can do.
51. As a metascience researcher, I want help for each check that names its required and optional inputs, so that I can use it without reading the source.
52. As a metascience researcher, I want each check's documentation to cite its source technique (Heathers 2025 chapter, or the DTA addition), so that I can read the method behind it.
53. As a peer reviewer, I want to check a manuscript's numbers in minutes without installing R or reading code, so that I can do it as part of a review.
54. As a peer reviewer, I want every output to say that an inconsistency is a reason to verify, not evidence of misconduct, so that I word my review fairly.
55. As a peer reviewer, I want tier-1 output to suggest common innocent explanations (a typo, a wrong denominator, a mislabelled metric), so that I ask the authors the right question.
56. As a journal editor, I want results I can paste into a query to authors, with the inputs and the evidence, so that the authors can reproduce the finding.
57. As the author of a flagged paper, I want the output to show exactly what was entered and why no reading fits, so that I can find and correct the mistake.
58. As the thesis author, I want manual mode built on the same check functions the pipeline will call, so that the thesis validates the code people actually use.
59. As the thesis author, I want manual mode to ship before the pipeline and the preregistration, so that it is useful on its own and doesn't wait for the thesis.
60. As the thesis author, I want every public test fixture to come from the book, invented numbers, or papers whose errors are already corrected or published, so that nothing paper-specific becomes public before submission.
61. As a contributor, I want each check to be a self-contained module with hand-worked examples as tests, so that I can add or review a check without understanding the others.
62. As a contributor, I want the logic for reading printed values (decimals, percent, inequalities, rounding intervals) to exist in one place, so that every check rounds the same way.
63. As a contributor, I want each check to have a property test showing that honestly computed, conventionally rounded inputs are never flagged, so that the main guarantee is enforced by the tests.
64. As a contributor, I want agreement with R `scrutiny` checked where the methods overlap, so that the implementations are cross-validated.
65. As a contributor, I want the test suite to run without R installed, so that anyone can run it.
66. As a contributor, I want the CLI tests to call the CLI in-process, so that they are fast and don't depend on how the package was installed.

## Implementation Decisions

**Checks included (deterministic, catalogue numbering):** #1 2×2 table
reconstruction (exists; to be adapted), A1 CI recomputation for
sensitivity/specificity, #3 simple numerical errors (percentage sums for
declared mutually exclusive categories; order of min ≤ Q1 ≤ median ≤ Q3
≤ max), #4 GRIM on percentages (known n, or the set of feasible n up to a
user bound), #2 participant-flow reconciliation (named counts plus
declared sum relations), #5 χ² (Pearson, Yates, Fisher), #6
independent-samples t (Student, Welch), #7 GRIM, #8 GRIMMER, #9 SD bounded
by range, #12 Z and Q against p, #13 one-way ANOVA from summaries, #14
regression coefficient / SE / statistic / p agreement and OR CI
log-symmetry, #15 DEBIT, #17 paired t with implied correlation, #18 F to p
conversion, A2 multiple-testing consistency. Build them in the order
the book presents them (Heathers 2025, §4.1 → §6.1), with each DTA
addition straight after the section it builds on, as listed in the
check catalogue's "Order of implementation". Each check's module,
documentation and tests cite the book section they implement, and the
book's worked examples become that check's first tests.

**One module per check, one public function per module.** Each function
takes keyword arguments: reported values as reported-value objects
(printed text, never floats) and true counts as integers. It returns that
check's own result type. Checks stay pure: no I/O, no LLM, no global
state.

**Result shape.** Every check's result has a common part: the tier, the
names of the inputs actually tested, whether the check is experimental,
and a short explanation. Each check adds its own evidence fields: witness
tables and their count (#1), the methods tried and which matched (A1, #5,
#6), feasible sample sizes (#4), the failing relation and its gap (#2),
the recomputed value range next to the reported value (all
statistic-recomputation checks), the implied correlation range (#17). The
existing 2×2 result is moved into this shape. Its behaviour and its tests
stay as they are.

**Tiers** stay as in the glossary: `INFEASIBLE` (tier 1, the only flag),
`UNUSUAL_ROUNDING` (fits only if some value was truncated), `FEASIBLE`,
`NOT_CHECKABLE`. No check in this spec returns a signal.

**Reported-value module (deep, shared).** It is the only place that reads
printed numbers. It handles decimals as claimed precision, percent versus
proportion, inequalities ("< .001", "> 0.05"), the "= .000" convention
(read as below half a unit), leading-dot and minus forms, and returns
closed conventional-rounding intervals plus the truncation interval. The
2×2 check's current reported-value type is moved here and extended.

**No-false-flag principle for recomputed statistics.** Every rounded input
is treated as an interval. A check returns `INFEASIBLE` only if no
combination of inputs within their intervals, under any accepted method
variant (as listed for each check above, plus one- and two-sided p where
it applies), reproduces the reported value under any accepted rounding.
Floating-point comparisons are biased towards feasibility by a small
tolerance. Exact rational arithmetic is used wherever no distribution
function is involved.

**Bounds are exact, not rules of thumb.** For example, #9 uses the
largest sample SD possible given min, max and n (including the n − 1
correction), not "half the range".

**Declarations that guard the scope.** GRIM, GRIMMER and DEBIT require the
user to declare the data type (integer-valued with a number of items, or
binary). Percentage sums require mutual exclusivity to be declared.
Without the declaration the check returns `NOT_CHECKABLE` with an
explanation. It never guesses.

**Thesis-core labelling.** A single registry of checks records, for each
check, its name, its one-line description, its catalogue source, and
whether it is thesis core or experimental. Until the pilot picks the
thesis core, only #1 is thesis core. Everything else is experimental.
This registry is also what the CLI uses to list and dispatch checks.

**CLI.** A `dtacheck` command with one subcommand per check (inputs as
flags), a `list` subcommand (registry contents), and a `run` subcommand
that takes an input file holding many labelled check entries for one
paper. The input file is TOML (readable by hand, parsed with the standard
library). Values in it are strings, so printed precision is kept. Output
is human-readable text by default, or JSON on request. The JSON shape
carries a schema version. Exit codes: 0 means it ran and found no tier-1
result; 1 means at least one tier-1 result; 2 means an input or usage
error. Every text output that contains a tier-1 result ends with the
"reason to verify, not evidence of misconduct" wording and lists common
innocent explanations.

**Dependencies.** The library may use SciPy for distribution functions.
Nothing else is added to the runtime. R is never a runtime or test-time
dependency.

**Packaging.** It stays one installable package with a console entry
point. The version moves to 0.1.0 when this spec is done. The README is
updated with manual-mode usage for both the library and the CLI, and the
framing wording.

## Testing Decisions

**What a good test is here.** It calls a check's public function, or the
CLI entry point, and asserts on the result. It never reaches into
helpers. Each hand-worked example writes its arithmetic in a comment, so
a reader can verify the expected answer without running code, as the
existing 2×2 tests already do.

**Seam 1: each check's public function.** For each check:
- hand-worked examples, the book's own where they exist (D10, test-first:
  examples are written before the implementation);
- at least one infeasible, one feasible and one not-checkable case, plus
  unusual-rounding cases where the check can produce them;
- a seeded property test: generate true underlying data, compute the
  reported values honestly, round them conventionally at random
  precision, and assert the check never returns `INFEASIBLE`. This is the
  most important test for each check;
- for every method variant the check accepts, an example where only that
  variant matches, which proves the variant really is tried.

**Seam 2: the CLI entry point, called in-process** with an argument list,
returning output and exit code. These tests cover input parsing (flags
and TOML files, strings kept as printed), text and JSON output, the
JSON schema version, the framing wording on tier-1 output, the
experimental label, all three exit codes, and readable errors for bad
input. They do not test check logic again.

**Reported-value module** is tested through the checks that use it.
Direct tests are only allowed for parsing printed forms that no check
exercises yet.

**`scrutiny` agreement (release gate).** Where a check overlaps with R
`scrutiny` (GRIM, GRIMMER, DEBIT, and others as they apply), a set of
inputs and `scrutiny`'s outputs is generated offline in R and committed
as a fixture, together with the R script that generated it. The Python
tests compare against the stored fixture, so R is never needed to run
them.

**Fixture sources (ADR 0001).** Only the book, invented numbers, or
papers whose errors are already corrected or published. No fixture from a
paper found during this project.

**Prior art:** the existing 2×2 tests (hand examples with worked comments
plus a seeded no-false-flag property test). Every new check follows that
file's pattern.

## Added after the first cut (2026-12-17)

Decided with the user: two catalogue entries first left out are in v0.1.0
and block ticket 18.

- Catalogue #10 (confusing SD and SE), ticket 29: a spread labelled SD,
  or labelled SE (implying SD = SE × √n), that the data's bounds (stated in the paper, observed, or
  declared by the user) rule out. Deterministic once the bounds are given.
- Catalogue #16's recalculation, ticket 28: t(df), χ²(df) and r(df)
  against p, without the underlying data (`statistic-to-p`). Values are
  entered as flags or TOML fields; no APA text is parsed (a later ticket,
  if ever: the pipeline extracts with an LLM, ADR 0002).

## Out of Scope

- The pipeline: corpus, adapters (JATS or PDF), LLM extraction, the
  analysis modules.
- Probabilistic checks (RIVETS, Carlisle-type) and the signal output
  type. They come after the pipeline (ADR 0001).
- Catalogue #11 (STALT): "p < 0.05" with a much smaller true p is
  imprecise but not impossible, so no tier fits it. Ticket 30 proposes it
  as a note (ticket 23's field), not a tier; needs triage.
- Parsing papers (PDF or APA text) in manual mode: values are entered.
- Catalogue #19, #20 (SPRITE), #21 (CORVIDS), #23, #24.
- A web form (stretch goal).
- The public release itself (pushing to a public remote or publishing to
  PyPI). That waits for clearance of early release and for the licence to
  be confirmed.

## Further Notes

- Until the pilot measures applicability and extraction reliability,
  everything except #1 is labelled experimental. Picking the thesis core
  later only changes the registry, never the checks.
- #1 still needs the book's worked example added as a test (noted in the
  catalogue).
- GRIMMER has a published variant with known bugs. Test it against
  `scrutiny` and the original paper's examples.
- When a check is implemented, update its status in the check catalogue
  (`todo` → `tests` → `impl`). `gated` is reserved for passing the full
  release gate.
- An untracked root-level `check-catalogue.md` duplicates the one under
  `docs/`. The `docs/` copy is the source of truth.
