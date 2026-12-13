# dtacheck is a public tool, built alongside the thesis

The tool is a **superset** of the thesis. The thesis covers the **thesis
core**: deterministic checks, chosen by applicability × extraction
reliability and validated end to end through the **pipeline**. The tool may
carry more checks, labelled *experimental*, which the thesis does not count
or validate. First release is **manual mode** (Python library + CLI) with
every deterministic check in the catalogue that passes the release gate
(ADR-0007). Long-term goal: a pipeline any paper can be run through. A web
form is a stretch goal.

## Considered Options

- **Thesis-first** (the original plan): the tool would only be as broad as
  the thesis. Dropped: manual mode makes more checks cheap to offer, and the
  public tool has value on its own.
- **Equal goals / tool-first**: every tool check validated in the thesis,
  or the thesis as a write-up of the tool. Rejected: scope would outgrow
  the 24-week clock.
