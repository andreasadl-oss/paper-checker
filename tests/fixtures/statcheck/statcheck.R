# Generate the statcheck agreement fixture: inputs and R statcheck's
# verdicts, for every statistic statcheck reads: t, F, chi-squared, r, Z
# and Q.
#
# Run offline, from the repository root (R 4.3.3 and statcheck 1.6.1 were
# used; both are asserted below, so a regeneration records what it used):
#
#   Rscript tests/fixtures/statcheck/statcheck.R
#
# It overwrites tests/fixtures/statcheck/statcheck.csv. The tests compare
# dtacheck with that file, so they never need R:
# tests/test_statistic_to_p_statcheck.py (t, chi-squared, r: statistic-to-p),
# tests/test_f_z_q_statcheck.py (F: f-to-p; Z and Q: z-or-q) and
# tests/test_decision_error_statcheck.py (the decision-error note). See
# docs/scrutiny-fixtures.md for the pattern.
#
# Inputs (ADR 0001): the four rows of the statcheck output in the book
# (Heathers 2025, §4.3 p. 20; Welch t with fractional df, entered here with
# df rounded down, as dtacheck takes a whole df) and invented numbers,
# nothing else. Statistics and p-values are built as text from whole
# numbers, so their printed decimals are exact, and statcheck reads them
# from an APA string ("t(28) = 2.20, p = .036") through its public
# statcheck() function, as a user would run it.
#
# statcheck is asked three ways:
#   error_two_sided  statcheck(pZeroError = FALSE): two-tailed t and r
#   error_one_sided  statcheck(pZeroError = FALSE, OneTailedTests = TRUE):
#                    one-tailed t and r (in the data's direction, |t|);
#                    chi-squared is the same either way
#   error_default    statcheck() with its defaults, where "p = .000" is
#                    always an error (pZeroError = TRUE)
# dtacheck reads "= .000" as p below .0005, so it is compared with the
# pZeroError = FALSE columns; error_default records where the defaults
# differ. Each run also records statcheck's decision_error (the reported
# and the computed p on different sides of alpha), with its defaults made
# explicit and written to the header: alpha = .05 and pEqualAlphaSig =
# TRUE (a p exactly at alpha counts as significant).
#
# The t, chi-squared and r rows come first and are generated exactly as
# before the F, Z and Q rows were added (same seed, same draws), so they
# did not change when the fixture was extended.

suppressPackageStartupMessages(library(statcheck))
stopifnot(packageVersion("statcheck") == "1.6.1", getRversion() == "4.3.3")
ALPHA <- 0.05
P_EQUAL_ALPHA_SIG <- TRUE
set.seed(20261217)

text_of <- function(m, d) {
  # m / 10^d as text with d decimals, exactly (m a whole number >= 0)
  if (d == 0) return(as.character(m))
  s <- formatC(m, width = d + 1, flag = "0", format = "d")
  paste0(substr(s, 1, nchar(s) - d), ".", substr(s, nchar(s) - d + 1, nchar(s)))
}
printed <- function(x, d, leading_zero = TRUE) {
  # x rounded half up to d decimals, as text, with its sign
  m <- floor(abs(x) * 10^d + 0.5)
  s <- text_of(m, d)
  if (!leading_zero) s <- sub("^0\\.", ".", s)
  if (x < 0 && m > 0) paste0("-", s) else s
}
p_of <- function(type, stat, df, one_sided, df2 = NA) {
  # The p of the test, from the true (unrounded) statistic
  if (type %in% c("chi2", "Q")) return(pchisq(stat, df, lower.tail = FALSE))
  if (type == "F") return(pf(stat, df, df2, lower.tail = FALSE))
  if (type == "Z") {
    tail <- pnorm(abs(stat), lower.tail = FALSE)
    return(if (one_sided) tail else min(1, 2 * tail))
  }
  t <- if (type == "r") stat * sqrt(df) / sqrt(1 - stat^2) else stat
  tail <- pt(abs(t), df, lower.tail = FALSE)
  if (one_sided) tail else min(1, 2 * tail)
}
p_text <- function(p, honest) {
  # A printed p: as dtacheck reads it, and as the APA string gives it.
  # "=" most often; else a threshold the p is below, or "ns" / "> .05".
  form <- sample(c("=", "<", ">"), 1, prob = c(0.75, 0.15, 0.10))
  thresholds <- c(0.001, 0.01, 0.05)
  if (form == "<") {
    below <- thresholds[p < thresholds]
    th <- if (honest && length(below)) below[1] else sample(thresholds, 1)
    s <- sub("^0\\.", ".", format(th, scientific = FALSE))
    return(c(paste("<", s), paste("p <", s)))
  }
  if (form == ">") {
    if (sample(c(TRUE, FALSE), 1)) return(c("n.s.", "ns"))
    return(c("> .05", "p > .05"))
  }
  d <- sample(1:4, 1)
  m <- floor(p * 10^d + 0.5)
  if (honest && runif(1) < 0.25) m <- max(0, m + sample(c(-1, 1), 1))  # a near miss
  m <- min(m, 10^d)
  s <- text_of(m, d)
  if (m < 10^d) s <- sub("^0\\.", ".", s)
  c(paste("=", s), paste("p =", s))
}

rows <- list()
add <- function(type, stat_text, df, p_pair, source, df2 = NA) {
  label <- type  # "chi2(2) = 7.81": statcheck reads it, and the .csv stays ASCII
  apa <- if (type == "Z") {
    # statcheck finds a Z only after a non-letter, so it is put in brackets
    paste0("(Z = ", stat_text, ", ", p_pair[2], ")")
  } else if (type == "F") {
    paste0("F(", df, ", ", df2, ") = ", stat_text, ", ", p_pair[2])
  } else {
    paste0(label, "(", df, ") = ", stat_text, ", ", p_pair[2])
  }
  rows[[length(rows) + 1]] <<- data.frame(
    type = type, statistic = stat_text, df = df, df2 = df2, p = p_pair[1],
    apa = apa, source = source, stringsAsFactors = FALSE
  )
}

# The book's statcheck output (§4.3 p. 20): Welch t, df rounded down.
book <- data.frame(t = c("13.974", "35.393", "-4.89", "12.655"), df = c(2516, 2382, 386, 359))
for (i in seq_len(nrow(book))) {
  add("t", book$t[i], book$df[i], c("< .001", "p < .001"), "Heathers 2025 section 4.3 p. 20 (df rounded down)")
}

# Invented: honest statistics with honest p (two-sided, or one-sided for t
# and r), some p nudged by one unit, and p-values drawn at random.
for (type in c("t", "chi2", "r")) {
  for (i in 1:400) {
    df <- switch(type,
      t = sample(c(1:12, 15, 20, 28, 30, 48, 60, 100, 250, 1000), 1),
      chi2 = sample(1:12, 1),
      r = sample(c(1:20, 28, 48, 60, 98, 148, 198, 498), 1)
    )
    stat <- switch(type,
      t = sample(c(-1, 1), 1) * abs(rnorm(1, sample(c(0, 1, 2, 3, 5)), 1)),
      chi2 = qchisq(runif(1, 1e-4, 1), df) * sample(c(1, 1, 1.5, 3), 1),
      r = tanh(rnorm(1, 0, 0.6))
    )
    d <- if (type == "r") sample(1:3, 1) else sample(0:3, 1)
    stat_text <- printed(stat, d, leading_zero = type != "r")
    if (type == "r" && abs(as.numeric(stat_text)) >= 1) next  # |r| >= 1 is an input error
    kind <- sample(c("honest", "one-sided", "random"), 1, prob = c(0.55, 0.15, 0.30))
    if (type == "chi2" && kind == "one-sided") kind <- "honest"
    p <- if (kind == "random") {
      if (runif(1) < 0.5) runif(1) else 10^-runif(1, 0, 5)
    } else {
      p_of(type, stat, df, kind == "one-sided")
    }
    add(type, stat_text, df, p_text(p, kind != "random"), paste("invented:", kind))
  }
}

# The same for F, Z and Q (Z has no df: entered as NA).
for (type in c("F", "Z", "Q")) {
  for (i in 1:400) {
    df <- switch(type, F = sample(1:6, 1), Z = NA, Q = sample(1:12, 1))
    df2 <- if (type == "F") sample(c(5:30, 40, 60, 100, 200, 500), 1) else NA
    stat <- switch(type,
      F = qf(runif(1, 1e-4, 1), df, df2) * sample(c(1, 1, 1.5, 3), 1),
      Z = sample(c(-1, 1), 1) * abs(rnorm(1, sample(c(0, 1, 2, 3, 5)), 1)),
      Q = qchisq(runif(1, 1e-4, 1), df) * sample(c(1, 1, 1.5, 3), 1)
    )
    d <- sample(0:3, 1)
    stat_text <- printed(stat, d)
    kind <- sample(c("honest", "one-sided", "random"), 1, prob = c(0.55, 0.15, 0.30))
    if (type != "Z" && kind == "one-sided") kind <- "honest"
    p <- if (kind == "random") {
      if (runif(1) < 0.5) runif(1) else 10^-runif(1, 0, 5)
    } else {
      p_of(type, stat, df, kind == "one-sided", df2)
    }
    add(type, stat_text, df, p_text(p, kind != "random"), paste("invented:", kind), df2)
  }
}

fixture <- do.call(rbind, rows)
fixture$id <- sprintf("r%04d", seq_len(nrow(fixture)))
texts <- setNames(fixture$apa, fixture$id)

verdict <- function(...) {
  res <- statcheck(texts, messages = FALSE, alpha = ALPHA, pEqualAlphaSig = P_EQUAL_ALPHA_SIG, ...)
  stopifnot(nrow(res) == length(texts), setequal(res$source, fixture$id))  # every string read, once
  res[match(fixture$id, res$source), ]
}
two <- verdict(pZeroError = FALSE)
one <- verdict(pZeroError = FALSE, OneTailedTests = TRUE)
default <- verdict()

fixture$statcheck_p <- signif(two$computed_p, 6)
fixture$error_two_sided <- two$error
fixture$error_one_sided <- one$error
fixture$error_default <- default$error
fixture$decision_error_two_sided <- two$decision_error
fixture$decision_error_one_sided <- one$decision_error
fixture$decision_error_default <- default$decision_error

out <- "tests/fixtures/statcheck/statcheck.csv"
writeLines(
  sprintf(
    "# statcheck %s, %s; alpha = %s, pEqualAlphaSig = %s",
    packageVersion("statcheck"), R.version.string, ALPHA, P_EQUAL_ALPHA_SIG
  ),
  out
)
suppressWarnings(write.table(
  fixture[, c("id", "type", "statistic", "df", "df2", "p", "apa", "statcheck_p",
              "error_two_sided", "error_one_sided", "error_default",
              "decision_error_two_sided", "decision_error_one_sided", "decision_error_default", "source")],
  out, sep = ",", row.names = FALSE, append = TRUE, fileEncoding = "UTF-8"
))
