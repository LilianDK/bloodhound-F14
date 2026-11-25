from pathlib import Path

import pytest

from bloodhound_f14 import __version__
from bloodhound_f14.paths import (
    DEFINITION_TERMS,
    list_confluence_pages,
    list_definitions,
    list_inputs,
    load_all_definitions,
    load_definition,
    load_prompt,
)

PROJECT_DEFINITIONS = Path(__file__).resolve().parents[1] / "definitions"


def test_version():
    assert __version__ == "0.1.0"


def test_list_inputs(tmp_path: Path):
    (tmp_path / "b.csv").write_text("x")
    (tmp_path / "a.txt").write_text("y")
    (tmp_path / ".gitkeep").write_text("")
    assert [p.name for p in list_inputs(tmp_path)] == ["a.txt", "b.csv"]


def test_load_prompt(tmp_path: Path):
    (tmp_path / "system.md").write_text("Hello", encoding="utf-8")
    assert load_prompt("system", tmp_path) == "Hello"
    with pytest.raises(FileNotFoundError):
        load_prompt("missing", tmp_path)


def test_list_definitions(tmp_path: Path):
    (tmp_path / "schema.yaml").write_text("a: 1")
    (tmp_path / ".gitkeep").write_text("")
    assert [p.name for p in list_definitions(tmp_path)] == ["schema.yaml"]
    assert list_definitions(tmp_path / "missing") == []


def test_project_has_all_definitions():
    defs = load_all_definitions(PROJECT_DEFINITIONS)
    assert set(defs) == set(DEFINITION_TERMS)
    assert all(text.startswith("Term:") for text in defs.values())


def test_load_definition_missing(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_definition("risk", tmp_path)


def test_list_inputs_includes_subfolders(tmp_path: Path):
    (tmp_path / "confluence").mkdir()
    (tmp_path / "confluence" / "page.html").write_text("<html/>")
    (tmp_path / "confluence" / ".gitkeep").write_text("")
    (tmp_path / "notes.txt").write_text("x")
    names = [p.relative_to(tmp_path).as_posix() for p in list_inputs(tmp_path)]
    assert names == ["confluence/page.html", "notes.txt"]


def test_list_confluence_pages(tmp_path: Path):
    (tmp_path / "space").mkdir()
    (tmp_path / "a.html").write_text("")
    (tmp_path / "space" / "b.HTM").write_text("")
    (tmp_path / "image.png").write_text("")
    assert [p.name for p in list_confluence_pages(tmp_path)] == ["a.html", "b.HTM"]
