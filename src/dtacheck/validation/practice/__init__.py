"""The practice paper (issue #51): an invented paper, and its labels done
right, for a labeller to learn on (docs/labelling-codebook.md)."""

from pathlib import Path

__all__ = ["ANSWERS", "PAPER", "SEED"]

PAPER = Path(__file__).with_name("practice.xml")
ANSWERS = Path(__file__).with_name("practice.labels.json")
SEED = 1  # draws descriptive rows 1, 2, 4, 6 and tests 1 to 4
