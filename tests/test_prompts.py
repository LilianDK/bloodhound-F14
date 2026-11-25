from pathlib import Path

import pytest

from bloodhound_f14.paths import DEFINITION_TERMS
from bloodhound_f14.prompts import render, render_prompt

ROOT = Path(__file__).resolve().parents[1]


def _defs(tmp_path: Path) -> Path:
    d = tmp_path / "definitions"
    d.mkdir()
    for term in DEFINITION_TERMS:
        (d / f"{term}.md").write_text(f"Term: {term}\n", encoding="utf-8")
    return d


def test_single_definition(tmp_path: Path):
    out = render("A {{definition:risk}} B", _defs(tmp_path))
    assert out == 'A <definition term="risk">\nTerm: risk\n</definition> B'


def test_all_definitions_and_variables(tmp_path: Path):
    out = render("{{definitions}}\n{{ input }}", _defs(tmp_path), input="Hello")
    for term in DEFINITION_TERMS:
        assert f'<definition term="{term}">' in out
    assert out.endswith("Hello")


def test_unknown_placeholder(tmp_path: Path):
    defs = _defs(tmp_path)
    with pytest.raises(KeyError):
        render("{{missing}}", defs)
    with pytest.raises(FileNotFoundError):
        render("{{definition:nonexistent}}", defs)


def test_example_prompt_renders():
    out = render_prompt("example", ROOT / "prompt", ROOT / "definitions", input="Some text")
    assert "{{" not in out
    assert out.count("<definition ") == len(DEFINITION_TERMS) + 2
