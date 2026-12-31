"""The UI in German: every text has a German version, and switching keeps the page as it is."""

import ast
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from bloodhound_f14 import paths, timeline_svg
from bloodhound_f14.timeline_palette import KIND_LABELS, TERM_LABELS
from bloodhound_f14.ui.documents_page import DOC_COLUMNS
from bloodhound_f14.ui.german import GERMAN
from bloodhound_f14.ui.layout import BANNER_TEXT, INTRO_TEXT

SRC = Path(timeline_svg.__file__).parent
UI = str(SRC / "ui" / "app.py")
VIEWS = ["Timeline", "New meeting", "Documents", "Send to docsi", "Projects"]


def _texts() -> set[str]:
    """All constant texts passed to t(...) or scene.t(...), and the constants shown through them."""
    found = {*VIEWS, *TERM_LABELS.values(), *KIND_LABELS.values(), *DOC_COLUMNS}
    found |= {*timeline_svg.SCRIPT_TEXTS, timeline_svg.HELP_TEXT, BANNER_TEXT, INTRO_TEXT}
    for file in [*(SRC / "ui").glob("*.py"), SRC / "timeline_svg.py"]:
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and node.args):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name == "t" and isinstance(node.args[0], ast.Constant):
                found.add(node.args[0].value)
    return found


def test_every_text_has_a_german_version():
    assert sorted(_texts() - set(GERMAN)) == []


def test_both_versions_have_the_same_values():
    for english, german in GERMAN.items():
        assert sorted(re.findall(r"{\w+}", english)) == sorted(re.findall(r"{\w+}", german)), (
            english
        )


def test_every_reason_of_a_refusal_has_a_german_version():
    known = [re.compile(re.sub(r"\\{\w+\\}", ".+", re.escape(text)) + "$") for text in GERMAN]
    for file in ("projects.py", "docsi.py", "pipeline.py"):
        source = (SRC / file).read_text(encoding="utf-8")
        for text in re.findall(r'raise \w+\(\s*f?"([^"]+)"', source):
            assert any(k.match(text) for k in known), text


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)


def test_button_switches_every_view_and_back(data):
    at = AppTest.from_file(UI).run()
    at.sidebar.radio[0].set_value("New meeting").run()
    at.sidebar.button(key="language").click().run()
    assert not at.exception
    assert at.title[0].value == "Neues Protokoll"  # still the same view
    assert at.sidebar.button(key="language").label == "EN"
    for view in VIEWS:
        at.sidebar.radio[0].set_value(GERMAN[view]).run()
        assert not at.exception
    assert at.title[0].value == "Projekte"
    at.sidebar.radio[0].set_value(GERMAN["Projects"])  # AppTest knows only the labels on screen
    at.sidebar.button(key="language").click().run()
    assert at.title[0].value == "Projects"
