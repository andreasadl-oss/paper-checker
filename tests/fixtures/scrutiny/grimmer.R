# Generate the GRIMMER agreement fixture: inputs and R scrutiny's verdicts.
#
# Run offline, from the repository root (R and scrutiny >= 1.0.0 needed):
#
#   Rscript tests/fixtures/scrutiny/grimmer.R
#
# It overwrites tests/fixtures/scrutiny/grimmer.csv.
# tests/test_grimmer_scrutiny.py compares dtacheck with that file, so the
# tests never need R. See docs/scrutiny-fixtures.md for the pattern.
#
# Inputs (ADR 0001): the book's GRIMMER example (Heathers 2025, §4.6 p. 28,
# both columns of the table) and invented numbers, nothing else. Means and
# SDs are built as text from whole numbers, so the printed decimals are
# exact; scrutiny gets the numbers and digits_x, digits_sd.
#
# Four readings are asked for, because dtacheck's tier 2 covers each value
# rounded or truncated independently:
#   up_or_down  both rounded (a tie either way)
#   trunc       both truncated
#   mixed       one rounded, the other truncated: for each whole sum S the
#               one reading of the mean allows, scrutiny is asked about the
#               exact mean S / (n * items), printed to 10 decimals (which
#               pins S), with the SD read the other way.

suppressPackageStartupMessages(library(scrutiny))
stopifnot(packageVersion("scrutiny") >= "1.0.0")

text_of <- function(m, d) {
  # m / 10^d as text with d decimals, exactly (m a whole number)
  sign <- ifelse(m < 0, "-", "")
  a <- abs(m)
  if (d == 0) return(paste0(sign, a))
  s <- formatC(a, width = d + 1, flag = "0", format = "d")
  paste0(sign, substr(s, 1, nchar(s) - d), ".", substr(s, nchar(s) - d + 1, nchar(s)))
}
decimals_of <- function(s) if (grepl(".", s, fixed = TRUE)) nchar(sub(".*\\.", "", s)) else 0L

book <- data.frame(
  x = c(".90", "1.43"), sd = c("1.88", "1.77"), n = 30, items = 1,
  source = "Heathers 2025 §4.6 p. 28"
)

set.seed(20261216)
rows <- list()
add <- function(x, sd, n, items, source) {
  rows[[length(rows) + 1]] <<- data.frame(x = x, sd = sd, n = n, items = items, source = source)
}
draw_n <- function() sample(c(2:6, 2:60, 7:120), 1)
draw_items <- function() sample(c(1, 1, 1, 1, 2, 3, 5), 1)

for (i in 1:250) {
  # Invented means and SDs drawn at random: mostly inconsistent.
  dx <- sample(c(1, 2, 2, 3), 1)
  dsd <- sample(c(1, 2, 2, 3), 1)
  n <- draw_n()
  items <- draw_items()
  add(text_of(sample((-2 * 10^dx):(7 * 10^dx), 1), dx),
      text_of(sample(0:(3 * 10^dsd), 1), dsd), n, items, "invented: random mean and SD")
}
for (i in 1:350) {
  # Invented honest data: whole-number scores, mean and SD rounded half up,
  # a third of them nudged by one unit in the mean or the SD.
  n <- draw_n()
  items <- draw_items()
  lo <- sample(-3:3, 1)
  scores <- sample(lo:(lo + sample(1:6, 1) * items), n, replace = TRUE)
  s <- sum(scores)
  q <- sum(scores^2)
  dx <- sample(c(1, 2, 2, 3), 1)
  dsd <- sample(c(1, 2, 2, 3), 1)
  mx <- round(s / (n * items) * 10^dx + 1e-9 * sign(s))
  sd_true <- sqrt((q - s^2 / n) / ((n - 1) * items^2))
  msd <- round(sd_true * 10^dsd + 1e-9)
  if (i %% 3 == 0) {
    if (runif(1) < 0.5) mx <- mx + sample(c(-1, 1), 1) else msd <- max(msd + sample(c(-1, 1), 1), 0)
  }
  add(text_of(mx, dx), text_of(msd, dsd), n, items, "invented: honest data, maybe nudged")
}
for (n in c(9, 10, 11, 99, 100, 101)) {
  # Both sides of the mean's checkability boundary, n * items = 10^digits_x,
  # with small SDs (which can still fail) and large ones (which cannot).
  for (sd in c("0.12", "0.48", "2.3", "3.05")) {
    for (x in c("2.5", "2.37", "4.1")) add(x, sd, n, 1, "invented: boundary of what can fail")
  }
}
for (n in 2:4) {
  # Few values: sums of squares with gaps.
  # Honest values, the SD nudged by one unit half the time.
  for (i in 1:20) {
    scores <- sample(0:7, n, replace = TRUE)
    s <- sum(scores)
    msd <- round(sqrt((sum(scores^2) - s^2 / n) / (n - 1)) * 100 + 1e-9)
    if (i %% 2 == 0) msd <- max(msd + sample(c(-1, 1), 1), 0)
    add(text_of(round(s / n * 100 + 1e-9), 2), text_of(msd, 2), n, 1, "invented: n <= 4")
  }
}
# On each boundary of what can fail (found by search; see test_grimmer_scrutiny.py):
# a sum-of-squares range exactly 2 long; an SD interval starting exactly at the
# least sum of squares; n <= 4, where a wide range still has gaps; and gaps
# for four values (Q = 8 with sum 2, Q = 28 with sum 0).
edges <- data.frame(
  x = c("1", "2", "2.5", ".5", "1.0", "1", "2", "3", "1", "0.50", "0.00"),
  sd = c("2.5", "2.5", "1.0", "0", "0", "2", "1", "2", "3", "1.53", "3.055"),
  n = c(5, 5, 11, 5, 5, 4, 3, 2, 4, 4, 4),
  items = c(1, 1, 1, 2, 2, 1, 1, 1, 1, 1, 1),
  source = "invented: edge of what can fail"
)
cases <- rbind(book, do.call(rbind, rows), edges)
cases$digits_x <- vapply(cases$x, decimals_of, integer(1))
cases$digits_sd <- vapply(cases$sd, decimals_of, integer(1))

verdict <- function(x, sd, n, dx, dsd, items, rounding) {
  grimmer(x = as.numeric(x), sd = as.numeric(sd), n = n, digits_x = dx, digits_sd = dsd,
          items_averaged = items, data_type = "integer", rounding = rounding)
}
sums_of <- function(x, n_items, dx, rounding) {
  # The whole sums S with S / n_items in the mean's interval for this reading.
  v <- as.numeric(x)
  u <- 10^-dx
  if (rounding == "up_or_down") {
    lo <- v - u / 2; hi <- v + u / 2
  } else if (v >= 0) {
    lo <- v; hi <- v + u
  } else {
    lo <- v - u; hi <- v
  }
  cands <- seq(floor(lo * n_items) - 1, ceiling(hi * n_items) + 1)
  # Exact test in whole numbers: S * 10^dx against the printed m +- 1/2, 0, 1.
  m <- round(v * 10^dx)
  scaled <- cands * 10^dx
  keep <- if (rounding == "up_or_down") {
    2 * scaled >= (2 * m - 1) * n_items & 2 * scaled <= (2 * m + 1) * n_items
  } else if (v >= 0) {
    scaled >= m * n_items & scaled < (m + 1) * n_items
  } else {
    scaled > (m - 1) * n_items & scaled <= m * n_items
  }
  cands[keep]
}
mixed <- function(x, sd, n, dx, dsd, items) {
  n_items <- n * items
  for (pair in list(c("up_or_down", "trunc"), c("trunc", "up_or_down"))) {
    for (s in sums_of(x, n_items, dx, pair[1])) {
      # The rounding asked for applies to this pinned mean too, so it must
      # stand for S / n_items under that rounding: truncated for "trunc".
      pinned <- if (pair[2] == "trunc") {
        m <- trunc(s / n_items * 1e10)
        sprintf("%s%.10f", if (m == 0 && s < 0) "-" else "", m / 1e10)
      } else {
        sprintf("%.10f", s / n_items)
      }
      if (isTRUE(verdict(pinned, sd, n, 10, dsd, items, pair[2]))) return(TRUE)
    }
  }
  FALSE
}
cases$up_or_down <- mapply(verdict, cases$x, cases$sd, cases$n, cases$digits_x, cases$digits_sd,
                           cases$items, "up_or_down")
cases$trunc <- mapply(verdict, cases$x, cases$sd, cases$n, cases$digits_x, cases$digits_sd,
                      cases$items, "trunc")
cases$mixed <- mapply(mixed, cases$x, cases$sd, cases$n, cases$digits_x, cases$digits_sd, cases$items)

out <- "tests/fixtures/scrutiny/grimmer.csv"
header <- sprintf("# Generated by tests/fixtures/scrutiny/grimmer.R with scrutiny %s, %s. Do not edit.",
                  packageVersion("scrutiny"), R.version.string)
writeLines(header, out)
cols <- c("x", "digits_x", "sd", "digits_sd", "n", "items", "up_or_down", "trunc", "mixed", "source")
suppressWarnings(write.table(cases[, cols], out, sep = ",", row.names = FALSE, quote = TRUE, append = TRUE))
cat("wrote", nrow(cases), "rows to", out, "\n")
