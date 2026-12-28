"""The corpus summary counts how many papers name a CI method and how many
name the test behind a p (ADR 0020), on invented papers."""

from dataclasses import replace

import test_ci_declarations as ci
import test_named_test as chi
from dtacheck.pipeline.runner import summarise


def corpus(*runs):
    runs = [replace(r, name=f"p{k}") for k, r in enumerate(runs)]
    return summarise(runs, [])["checks"]


def test_papers_naming_a_ci_method():
    silent = "95% confidence intervals were calculated."
    checks = corpus(
        ci.paper(),  # Wilson
        ci.paper(methods="95% CIs were Wilson intervals for sensitivity and Wald intervals for specificity.", quoted=("Wilson", "Wald")),
        ci.paper(methods="95% CIs were obtained by bootstrapping.", quoted=("bootstrapping",)),
        ci.paper(methods=silent, quoted=()),
        ci.paper(methods=silent, quoted=("95% confidence intervals",)),  # no name in it
        ci.paper(methods="95% CIs were calculated by the method of Doe.", quoted=("method of Doe",)),
        ci.paper(methods="95% CIs for the AUC were calculated by DeLong's method.", quoted=("DeLong's method",)),  # of no such CI
        chi.paper(),  # no CI at all
    )["sens-spec-ci"]
    assert checks["extracted"]["papers"] == 7
    assert checks["method_named"] == {
        "papers": 3, "by_method": {"other": 1, "wald": 1, "wilson": 2}, "not_recognised": {"papers": 1}}


def test_papers_naming_the_test():
    unnamed = {"methods": "Groups were compared.", "quoted": ()}
    checks = corpus(
        chi.paper(),
        chi.paper(methods="Groups were compared with Fisher's exact test.", quoted=("Fisher's exact test",)),
        chi.paper(methods="Groups were compared with McNemar's test.", quoted=("McNemar's test",)),
        chi.paper(methods="Groups were compared by the method of Doe.", quoted=("method of Doe",)),
        chi.paper(**unnamed),
        chi.paper(**unnamed, p="χ2 = 0.96, p = .33", chi2="0.96 @ t1[1,3]"),  # its χ² says which test it is
        ci.paper(),  # no test at all
    )["chi-squared"]
    one = {"papers": 1, "tests": 1}
    assert checks["test_named"] == {
        "papers": 3, "tests": 3, "by_test": {"chi-squared": one, "fisher": one, "other": one}, "not_recognised": one,
        "p_alone": {"papers": 5, "tests": 5, "named": {"papers": 3, "tests": 3}}}
