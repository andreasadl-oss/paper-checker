# How to label a paper

> **Not in use since 2026-12-31.** No paper is labelled by hand (ADR 0024). Kept
> because the comparison code and its tests use the practice paper.

Your labels are the yardstick. A computer program reads numbers out of papers, and
we compare what it read with what you read. So:

- **Never look at anything the program found**, for any paper, until all papers
  are labelled. Do not ask what it found either.
- Label what the paper **says**, also if it is clearly wrong. Never correct,
  calculate or round anything.
- If you cannot decide, say so ("not sure", below). A guess is worse.

You get one web page per paper. Open it by double-clicking. It works without
internet, and nothing is sent anywhere. Do the practice paper first (last section).

## The steps

1. **Read the paper** on the page, tables included.
2. **Count** how many items of each of the five kinds it has (next section). Type the five numbers,
   0 if there are none, and lock them.
3. The page then **names the items to label**, for example "Descriptive rows:
   number 1, 2, 4, 6 of 6". It chooses 4 of each kind by chance. In a few papers,
   marked "(full)", you label all of them.
4. Open an item. **Click a table cell, or select words with the mouse**. If the cell holds
   several numbers, click the one you want in the box "Picked". Then click the line where it
   belongs, for example "SD". Repeat, then **Save this item**.
5. When every item has a ✓, **export** the file and hand it in.

Your work is kept when you close the page, in the same browser on the same
computer. Export a file at the end of each day as a copy; "Import a file" brings it back.

Found out later that a count was wrong? Click ✎ beside it and give the right
number and the reason. This is allowed. It is only recorded, and it may change
which items you label.

## What to count, and in which order

**Order:** go through the tables first, from the top of the page down. In a table
go row by row, and in a row from left to right. Then add what stands only in the
text, from the top. Then what stands only in the abstract. Count something once, even if it stands in
a table, the text and the abstract. Tables shown only as a picture are not counted.

| Kind | One item is | Example |
|---|---|---|
| **Test results** | one test, compared with one best available test, at one cutoff, in one group of patients, for one reader | A table with cutoffs 5 and 10 has 2. The same for men and women apart: 4. |
| **Descriptive rows** | one variable in one group, with its mean, SD, median, IQR or range | "Age, mean (SD)" for cases and controls is 2. If the range of age has a table row of its own, it is still the same item. |
| **Tables with percentages** | one whole table that gives numbers of people with their percentages, "18 (45.0)" | One table is 1, however many rows it has. Percentages in the text do not count, nor do tables of test results. |
| **Statistical tests** | one comparison with its p-value or its test statistic (t, F, chi-squared, ...) | A column "p" with 5 values has 5. |
| **Regression rows** | one variable in one regression model | A table with 2 variables has 2; for two models, 4. These are not also counted as statistical tests. |

One table can hold several kinds. A usual Table 1 has descriptive rows, is one
table with percentages, and has a p-value per row.

## What to fill in

**As printed.** Take exactly what the paper shows: `87.5%` with its % sign if it stands
there, `.23` without a zero, `< .001` with its sign, `0·85` with its dot. Take the
number alone, not its brackets: from `54.2 (9.8)` the mean is `54.2` and the SD `9.8`.

**Which place.** Each value needs **one** place. If it is printed several times:

1. a table comes before the text, and the text before the abstract;
2. if there are still several, the first one.

In a **(full)** paper, add **every** place where the value is printed, the abstract too. Click the
same line once for each place. If two places give different numbers for the same thing ("87.5%" and
"88%"), add both.

**Names.** For a name, take the shortest words that say it: "Age", not "Age, years, mean (SD)".

**What sets it apart.** Fill in the cutoff, the group of patients ("Cases") or the reader, if
there is one. Leave it empty if the result is for everyone.

**Ranges and confidence intervals.** Each end is a value of its own. From `87.5
(73.9–94.5)`: sensitivity `87.5`, lower end `73.9`, upper end `94.5`. The same for an IQR and a
range. An IQR given as one number (`IQR 7.7`) is left out. Only 95% intervals count.
A standard error (SE) is not an SD.

**The number of people** often stands in the column heading. From "Cases (n = 40)"
take `40`. If the row has its own number, take that one.

**Merged cells.** One cell can belong to several rows or columns, like one p-value beside
"Sex", "Women" and "Men". It is one value of one item: click it once.

**Footnotes** can be selected like text. If "n (%)" or a group's number stands only in a
footnote, take it from there. The small raised letters are not part of a number.

**Words.** Some lines ask for words: "two-sided", "ranges from 0 to 20", "10 items, each scored 0–2".
Select just these words. If "All tests were two-sided" stands once in the Methods, use it for every test.
The same goes for how results were made: "Wilson confidence intervals" under a table belongs to every test
result of that table, "Two readers" in the Methods to every test result they read. Take words
only for what they are about: "chi-squared test for categorical variables" names the test for sex, not for age.

**Two kinds of prevalence.** "Prevalence" is the share of people in the study who have the disease. If PPV or NPV
were computed for other people ("assuming a prevalence of 10%"), that `10%` goes in the line
"Prevalence that PPV and NPV were computed for".

**Leave empty** what the paper does not give. An empty line means "I looked, and it is not there".

### Tables with percentages

You do not copy the numbers. You show where they are:

- the words "n (%)": one place where they stand;
- **each group**: its name, its number of people, the column with the numbers of people and the column with the
  percentages. For `18 (45.0)` both are the same column: click the cell once, then both lines. A
  column "Total" or "All" is a group too, without a name.
- **each variable**: its name, and each of its rows. For "Sex" click a number in the row
  "Women", then one in the row "Men". "Smoker" has one row.
- Leave out variables without percentages, such as "Age, mean (SD)".

### Not sure

Click **?** beside the line, and write a few words why. For a whole item, use the
last **?** at the bottom. What you mark this way is left out of the score and only counted, so it
costs nothing. Use it if:

- it is not clear which group or cutoff a number belongs to;
- two readings are both sensible ("± 9.8" and nothing says SD or SE);
- the page shows the table garbled.

You may still fill in what you think it is.

## Practice

The practice paper is invented. Open `practice.html`, count, and label it. Count first,
then look here:

| Kind | Count | Why |
|---|---|---|
| Test results | 3 | Cutoffs 5 and 10 in Table 2; then "younger than 50 years", only in the text |
| Descriptive rows | 6 | Age, marker and symptom score, each for cases and for controls |
| Tables with percentages | 1 | Table 1 |
| Statistical tests | 5 | The p-values of age, marker, symptom score, sex and smoking. "t(98) = 1.20" in the text is the test for age again. |
| Regression rows | 2 | Age and marker in Table 3 |

Some answers that need care:

| Item | Line | Answer | Why |
|---|---|---|---|
| Test result 1 | Sensitivity | `87.5`, Table 2 | not `87.5%` in the text, nor `88%` in the abstract: the table comes first |
| Test result 1 | True positives | `35` | as in the table; do not calculate it |
| Test result 1 | Number with the disease | `40`, heading of Table 2 | from "40 cases" |
| Test result 1 | PPV, and the prevalence it was computed for | `33%`, `10%` | only in the text; `10%` is not the prevalence in this study |
| Test results 1 and 2 | Words naming how the CIs were computed | `Wilson` | footnote of Table 2 |
| Test result 3 | Words naming how the CIs were computed | empty | that footnote is about Table 2 only |
| Test results 1 to 3 | Words on several readers, and how they became one | `Two readers`, `in consensus` | said once in the Methods, for all |
| Test result 3 | Sensitivity | `83%` | its % sign stands there |
| Test result 3 | Number with the disease | `18` | the group is "younger than 50 years" |
| Test result 3 | Specificity | empty | not given for this group |
| Descriptive row 2 | Mean, SD | `51.7`, `10.4` | row 1 is age in cases, row 2 age in controls |
| Descriptive row 6 | Words saying which values are possible | `ranges from 0 to 20` | in the Methods |
| Statistical test 1 | t, degrees of freedom, p | `1.20`, `98` and `.23` | t and 98 stand only in the text; p is in the table |
| Statistical test 4 | p-value | `.33` | the merged cell beside "Sex" |
| Statistical test 4 | Words naming the test | `chi-squared test` | in the Methods, for categorical variables; tests 1 to 3 have none |
| Table 1 with percentages | Variable "Sex" | rows "Women" and "Men" | not the row "Sex", which has no numbers |
| Regression row 1 | Coefficient | `0.03` | B, not the odds ratio 1.03 |
| Regression row 1 | 95% CI | `0.99`, `1.07` | the one printed in the row |

Then export your file. The person who gave you the pages can list every difference from
the full answers. Talk these through before you start on real papers.

---

## For the person running it

Run from the repository root. Everything goes under `data/private/labelling/` (git-ignored, ADR 0010).

```
uv run python -m dtacheck.validation practice                        # writes practice.html
uv run python -m dtacheck.validation practice PRACTICE.labels.json   # lists what differs from the answers
uv run python -m dtacheck.validation draw pilot                      # 25 papers, 4 of them full; once, before labelling
uv run python -m dtacheck.validation pages pilot                     # pilot/pages/<paper>.html
uv run python -m dtacheck.validation compare pilot frontier=DIR open=DIR
```

Put the exported files in `data/private/labelling/pilot/labels/` before `compare`; each `DIR` holds one model's
paper records. What correct, wrong, missed, accuracy and found mean, and how items are
matched: `src/dtacheck/validation/compare.py`. The answers: `src/dtacheck/validation/practice/practice.labels.json`.
Keep `comparison.txt` and the pipeline's results away from the labeller until all papers are done.
