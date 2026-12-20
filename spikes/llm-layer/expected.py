"""Expected values for fixture.xml, written by hand from the fixture (never
from running the code). Keyed by a lower-case fragment of the index test's
name; values are the printed strings."""

EXPECTED = {
    "assay a": {
        "tp": "103", "fp": "22", "fn": "17", "tn": "178",
        "n_with_condition": "120", "n_without_condition": "200", "n_total": "320",
        "sensitivity.point": "85.8", "sensitivity.ci_lower": "78.3", "sensitivity.ci_upper": "91.5",
        "specificity.point": "89.0", "specificity.ci_lower": "83.8", "specificity.ci_upper": "93.0",
    },
    "score b": {
        "tp": "91", "fp": "12", "fn": "29", "tn": "188",
        "n_with_condition": "120", "n_without_condition": "200", "n_total": "320",
        "sensitivity.point": "75.8", "sensitivity.ci_lower": "67.2", "sensitivity.ci_upper": "83.2",
        "specificity.point": "94.0", "specificity.ci_lower": "89.8", "specificity.ci_upper": "96.9",
    },
}
