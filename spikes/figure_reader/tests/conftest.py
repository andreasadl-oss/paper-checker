import sys
from pathlib import Path

# The spike is not a package: make reader.py, render.py, ... importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
