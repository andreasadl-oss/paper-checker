# Hand-written JATS fixtures

Invented articles, one per case the JATS adapter must handle (issue #42).
Every number, name and sentence is made up (ADR 0010); none comes from a
real paper. They use the JATS elements PMC articles use, without a DTD.

| File | Case |
|---|---|
| `simple_table.xml` | sections, paragraphs (one with an xref) and a plain 2×2 results table |
| `merged_headers.xml` | a two-row header with `colspan`, and a row label spanning two rows |
| `table_footnote.xml` | a cell linked to a table footnote that gives a denominator |
| `table_image.xml` | a table printed only as an image (`<graphic>`, no `<table>`) |
| `figure.xml` | a figure (an ROC curve) with caption and image file |
| `supplement.xml` | supplementary material: a spreadsheet and a PDF |
| `provenance.xml` | the provenance check's cases (issue #43): decimal marks, minus signs and en dashes, token boundaries, a table footnote, captions (a table, a figure, a table printed only as an image), an abstract paragraph and table |
| `cutoff_subgroup.xml` | the example paper records' document (issue #43): a table split by cutoff, one by cutoff × subgroup, a value only in the text |
| `table_and_text.xml` | an example paper record's document (issue #43): estimates printed both in a table and, with a middle dot, in the text |
| `occurrences_differ.xml` | an example paper record's document (issue #46): two readers' estimates and CIs in one cell each, two of them printed differently in the text |
| `render.xml` | how extraction shows a document to the model (issue #45): an abstract left out, a header with `rowspan` and `colspan`, a cell citing a footnote, an empty cell, a table printed only as an image, a figure |
| `stated_scale.xml` | the percent scale as an extracted fact (issue #66): headers "Sensitivity (%)" and "Prevalence (%)" over bare cells, one small ("0.8": below 1 under a stated percent, an input error); a caption "Values are percentages"; a table stating no scale; a "%" header over "0.86" that the text prints as "86%"; which values a header's scale covers: an "n (%)" header beside a bare sensitivity, a spanning "Accuracy (%)" over two sub-columns, a row label "Prevalence, %"; a "%" in a body cell (not a header) above a bare sensitivity; a row label "Prevalence, %" in a second label column |
| `table1.xml` | Table 1 summaries (issue #67): participant characteristics by group (cases n = 20, controls n = 40), a median (IQR) and a range in separate rows, a mean (SD) above its range (the book's §4.1.5 sample), a median printed below its own range minimum, and some values again in the text (one SD printed differently) |
| `tests.xml` | hypothesis tests (issue #68), on the book's examples: two groups' mean (SD) with a p in Table 1 and t(58) in the text (§4.2.1); before and after scores stated paired (§4.2.2); three groups with F(2, 57) (§4.2.3); a 2×2 table of counts with p (§4.2.5); a DeLong Z stated one-sided and a Cochran's Q; "All of these tests were two-sided" in the Methods |
| `regression.xml` | regression rows (issue #69): a linear model's table (B, SE, t, p; the residual df in the caption), a logistic model's table (OR, SE, z, p, 95% CI; one row with only the OR, p and CI), a B with its SE, Wald and p in the text; "All tests were two-sided" in the Methods |
| `frequencies.xml` | frequency rows (issue #49): counts with percentages for two groups under "n (%)" headers, on the examples agreed on the issue (a variable under a heading whose counts add up to n, one with missing participants, one that fits no denominator, one printing its own denominator); sites of lesions under the number of patients; a percentage without its count |
| `inventory.xml` | the inventory (issue #47): a table as markup and one only as an image, a supplement, figures of each kind (a STARD flow diagram, a "receiver operating characteristic" curve, a scatter plot, a Bland–Altman plot as other), sensitivity and specificity only in the text, a stated score range |
