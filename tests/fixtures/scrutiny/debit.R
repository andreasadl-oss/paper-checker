# Generate the DEBIT agreement fixture: inputs and R scrutiny's verdicts.
#
# Run offline, from the repository root (R and scrutiny >= 1.0.0 needed):
#
#   Rscript tests/fixtures/scrutiny/debit.R
#
# It overwrites tests/fixtures/scrutiny/debit.csv.
# tests/test_debit_scrutiny.py compares dtacheck with that file, so the
# tests never need R. See docs/scrutiny-fixtures.md for the pattern.
#
# Inputs (ADR 0001): the book's DEBIT examples (Heathers 2025, §6.1: Regnerus
# 2012, Table 1, p. 40; Figure 9, p. 41, which plots scrutiny's own example
# data `pigs3`, n = 1683) and invented numbers, nothing else. Means and SDs
# are built as text from whole numbers, so the printed decimals are exact;
# scrutiny gets the numbers and digits_x, digits_sd.
#
# scrutiny is asked with formula = "exact" (whole counts of ones, as
# dtacheck) and data_type = "integer", once per SD denominator, because
# dtacheck tries both and reports which fits:
#   sample_*    sd_meaning = "sd_sample" (n - 1)
#   pop_*       sd_meaning = "sd_pop" (n)
# and under three readings, because dtacheck's tier 2 covers each value
# rounded or truncated independently:
#   *_up_or_down  both rounded (a tie either way)
#   *_trunc       both truncated
#   mixed         one rounded, the other truncated, either SD: for each whole
#                 count k the one reading of the mean allows, scrutiny is
#                 asked about the exact mean k / n, printed to 10 decimals
#                 (which pins k), with the SD read the other way.

suppressPackageStartupMessages(library(scrutiny))
stopifnot(packageVersion("scrutiny") >= "1.0.0")

text_of <- function(m, d) {
  # m / 10^d as text with d decimals, exactly (m a whole number >= 0)
  if (d == 0) return(as.character(m))
  s <- formatC(m, width = d + 1, flag = "0", format = "d")
  paste0(substr(s, 1, nchar(s) - d), ".", substr(s, nchar(s) - d + 1, nchar(s)))
}
decimals_of <- function(s) if (grepl(".", s, fixed = TRUE)) nchar(sub(".*\\.", "", s)) else 0L
sd_text <- function(k, n, sample, d, nudge = 0) {
  # The SD of k ones among n, rounded half up to d decimals, exactly enough:
  # the 1e-9 keeps a float just below a half from rounding down.
  v <- k * (n - k) / (if (sample) n * (n - 1) else n * n)
  text_of(max(round(sqrt(v) * 10^d + 1e-9) + nudge, 0), d)
}

regnerus <- data.frame(
  x = c("0.41", "0.15", "0.34", "0.21", "0.45", "0.12", "0.55", "0.36", "0.07", "0.11", "0.85", "0.06",
        "0.19", "0.11", "0.07", "0.13", "0.40", "0.01", "0.01", "0.01", "0.06", "0.17", "0.19", "0.15",
        "0.15", "0.28", "0.26", "0.15", "0.08", "0.08", "0.13", "0.19", "0.25", "0.14", "0.05", "0.01",
        "0.01", "0.22"),
  sd = c("0.49", "0.36", "0.47", "0.41", "0.50", "0.32", "0.50", "0.48", "0.25", "0.32", "0.36", "0.23",
         "0.39", "0.32", "0.26", "0.33", "0.49", "0.10", "0.75", "0.75", "0.23", "0.38", "0.40", "0.36",
         "0.35", "0.45", "0.44", "0.36", "0.28", "0.28", "0.34", "0.39", "0.43", "0.34", "0.22", "0.11",
         "0.10", "0.42"),
  n = c(2988, 2988, 2669, 2952, 2988, 2988, 2960, 2961, 2953, 2934, 2946, 1056, 1869, 2911, 2877, 2874,
        rep(2988, 22)),
  source = "Heathers 2025 §6.1 p. 40"
)
figure <- data.frame(
  x = sprintf("%.2f", pigs3$x), sd = sprintf("%.2f", pigs3$sd), n = pigs3$n,
  source = "Heathers 2025 §6.1 p. 41 (scrutiny pigs3)"
)

set.seed(20261217)
rows <- list()
add <- function(x, sd, n, source) {
  rows[[length(rows) + 1]] <<- data.frame(x = x, sd = sd, n = n, source = source)
}
draw_n <- function() sample(c(2:12, 2:80, 13:400, 400:5000), 1)

for (i in 1:250) {
  # Invented means and SDs drawn at random: mostly inconsistent.
  dx <- sample(c(1, 2, 2, 3), 1)
  dsd <- sample(c(1, 2, 2, 3), 1)
  add(text_of(sample(0:10^dx, 1), dx), text_of(sample(0:(6 * 10^(dsd - 1)), 1), dsd), draw_n(),
      "invented: random mean and SD")
}
for (i in 1:250) {
  # Invented near misses: the SD of a random mean drawn from the curve, then
  # moved off it by a few units.
  n <- draw_n()
  dx <- sample(c(1, 2, 2, 3), 1)
  dsd <- sample(c(1, 2, 2, 3), 1)
  k <- sample(0:n, 1)
  add(text_of(round(k / n * 10^dx + 1e-9), dx), sd_text(k, n, runif(1) < 0.5, dsd, sample(-3:3, 1)), n,
      "invented: near the curve")
}
for (i in 1:350) {
  # Invented honest data: k ones among n, mean and SD (either denominator)
  # rounded half up or truncated, a third of them nudged by one unit.
  n <- draw_n()
  k <- sample(0:n, 1)
  dx <- sample(c(1, 2, 2, 3), 1)
  dsd <- sample(c(1, 2, 2, 3), 1)
  sample_sd <- runif(1) < 0.6
  truncate_x <- runif(1) < 0.15
  mx <- if (truncate_x) floor(k / n * 10^dx + 1e-9) else round(k / n * 10^dx + 1e-9)
  v <- k * (n - k) / (if (sample_sd) n * (n - 1) else n * n)
  msd <- if (runif(1) < 0.15) floor(sqrt(v) * 10^dsd + 1e-9) else round(sqrt(v) * 10^dsd + 1e-9)
  if (i %% 3 == 0) {
    if (runif(1) < 0.5) mx <- min(max(mx + sample(c(-1, 1), 1), 0), 10^dx) else msd <- max(msd + sample(c(-1, 1), 1), 0)
  }
  add(text_of(mx, dx), text_of(msd, dsd), n, "invented: honest data, maybe nudged")
}
for (n in 2:6) {
  # Few values: the sample and population SDs differ most.
  for (k in 0:n) {
    for (sample_sd in c(TRUE, FALSE)) {
      add(text_of(round(k / n * 100 + 1e-9), 2), sd_text(k, n, sample_sd, 2), n, "invented: n <= 6")
    }
  }
}
# Edges: ends of the scale, exact halves, SDs above any binary data, a mean that
# fails GRIM, and the hand examples of tests/test_debit.py.
edges <- data.frame(
  x = c("1.00", "1.00", "0", "0.2", "0.3", "0.50", "0.45", "0.5", "0.5", "0.4", "0.42", "0.4", "0.4", "0.5",
        "1", "0.0"),
  sd = c("0.00", "0.10", "0", "0.43", "0.43", "0.75", "0.50", "0.53", "0.50", "0.51", "0.53", "0.5", "0.3",
         "0.71", "0", "0.1"),
  n = c(20, 20, 20, 4, 4, 2988, 7, 10, 10, 10, 7, 2988, 2988, 2, 3, 5),
  source = "invented: edge"
)
cases <- rbind(regnerus, figure, do.call(rbind, rows), edges)
cases$digits_x <- vapply(cases$x, decimals_of, integer(1))
cases$digits_sd <- vapply(cases$sd, decimals_of, integer(1))

verdict <- function(x, sd, n, dx, dsd, meaning, rounding) {
  isTRUE(debit(x = as.numeric(x), sd = as.numeric(sd), n = n, digits_x = dx, digits_sd = dsd,
               data_type = "integer", sd_meaning = meaning, formula = "exact", rounding = rounding))
}
counts_of <- function(x, n, dx, rounding) {
  # The whole counts k in 0..n with k / n in the mean's interval for this reading.
  m <- round(as.numeric(x) * 10^dx)
  k <- 0:n
  scaled <- k * 10^dx
  keep <- if (rounding == "up_or_down") {
    2 * scaled >= (2 * m - 1) * n & 2 * scaled <= (2 * m + 1) * n
  } else {
    scaled >= m * n & scaled < (m + 1) * n
  }
  k[keep]
}
mixed <- function(x, sd, n, dx, dsd) {
  for (pair in list(c("up_or_down", "trunc"), c("trunc", "up_or_down"))) {
    for (k in counts_of(x, n, dx, pair[1])) {
      # The rounding asked for applies to this pinned mean too, so it must
      # stand for k / n under that rounding: truncated for "trunc".
      pinned <- if (pair[2] == "trunc") sprintf("%.10f", trunc(k / n * 1e10) / 1e10) else sprintf("%.10f", k / n)
      for (meaning in c("sd_sample", "sd_pop")) {
        if (verdict(pinned, sd, n, 10, dsd, meaning, pair[2])) return(TRUE)
      }
    }
  }
  FALSE
}
for (meaning in c("sample", "pop")) {
  for (rounding in c("up_or_down", "trunc")) {
    cases[[paste0(meaning, "_", rounding)]] <- mapply(
      verdict, cases$x, cases$sd, cases$n, cases$digits_x, cases$digits_sd, paste0("sd_", meaning), rounding
    )
  }
}
cases$mixed <- mapply(mixed, cases$x, cases$sd, cases$n, cases$digits_x, cases$digits_sd)

out <- "tests/fixtures/scrutiny/debit.csv"
header <- sprintf("# Generated by tests/fixtures/scrutiny/debit.R with scrutiny %s, %s. Do not edit.",
                  packageVersion("scrutiny"), R.version.string)
writeLines(header, out)
cols <- c("x", "digits_x", "sd", "digits_sd", "n", "sample_up_or_down", "pop_up_or_down", "sample_trunc",
          "pop_trunc", "mixed", "source")
suppressWarnings(write.table(cases[, cols], out, sep = ",", row.names = FALSE, quote = TRUE, append = TRUE))
cat("wrote", nrow(cases), "rows to", out, "\n")
