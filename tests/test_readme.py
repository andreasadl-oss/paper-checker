"""The README's examples run as printed.

A researcher copies these first, so a renamed flag, input or check must
break a test, not the README. A sample output shown in full must be what
its command prints; shortened ones are not compared. Every `dtacheck`
command in a ```bash block must run
without an input error (exit 0 or 1, never 2), every ```toml block must be
a file `dtacheck run` accepts, and every ```python block must run. The
first TOML block that names a paper is `paper.toml`, which the `dtacheck
run paper.toml` lines read.
"""

import re
import shlex
from pathlib import Path

import pytest

from dtacheck.cli import EXIT_FLAGGED, EXIT_OK, main
from dtacheck.registry import REGISTRY

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")


def blocks(language):
    return re.findall(rf"^```{language}\n(.*?)^```", README, flags=re.M | re.S)


def commands():
    """Each `dtacheck ...` line of the bash blocks, continuations joined, comments cut."""
    found = []
    for block in blocks("bash"):
        for line in block.replace("\\\n", " ").splitlines():
            words = shlex.split(line, comments=True)
            if words[:1] == ["dtacheck"]:
                found.append(words[1:])
    return found


TOML_BLOCKS = blocks("toml")
PAPER_TOML = next(b for b in TOML_BLOCKS if b.startswith("paper ="))


def test_readme_has_examples():
    assert len(commands()) > 20
    assert TOML_BLOCKS and blocks("python")


@pytest.mark.parametrize("argv", commands(), ids=" ".join)
def test_command_runs(argv, tmp_path, monkeypatch, capsys):
    (tmp_path / "paper.toml").write_text(PAPER_TOML, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    code = main(argv)
    assert code in (EXIT_OK, EXIT_FLAGGED), capsys.readouterr().err


@pytest.mark.parametrize("toml", TOML_BLOCKS, ids=lambda b: b.splitlines()[0])
def test_toml_block_runs(toml, tmp_path, capsys):
    path = tmp_path / "entries.toml"
    path.write_text(toml, encoding="utf-8")
    code = main(["run", str(path)])
    assert code in (EXIT_OK, EXIT_FLAGGED), capsys.readouterr().err


@pytest.mark.parametrize("source", blocks("python"))
def test_python_block_runs(source):
    exec(compile(source, "README.md", "exec"), {})


FULL_OUTPUTS = re.findall(r"^<!-- output of: (.*?) -->\n```\n(.*?)^```", README, flags=re.M | re.S)


def test_full_outputs_are_marked():
    assert len(FULL_OUTPUTS) >= 2


@pytest.mark.parametrize("command, shown", FULL_OUTPUTS, ids=[c for c, _ in FULL_OUTPUTS])
def test_full_output_is_what_the_command_prints(command, shown, tmp_path, monkeypatch, capsys):
    # A sample output shown in full is marked <!-- output of: COMMAND -->
    # and must be exactly what COMMAND prints; shortened ones are not marked.
    (tmp_path / "paper.toml").write_text(PAPER_TOML, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    words = shlex.split(command)
    assert words[0] == "dtacheck"
    main(words[1:])
    assert capsys.readouterr().out.strip() == shown.strip()


def test_every_check_has_a_command_line_example():
    shown = {argv[0] for argv in commands()}
    assert set(REGISTRY) <= shown, sorted(set(REGISTRY) - shown)
