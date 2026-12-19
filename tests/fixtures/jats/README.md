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
