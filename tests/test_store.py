from datetime import date

import pytest

from bloodhound_f14 import paths
from bloodhound_f14.items import Finding, Item, load_findings, save_findings, save_items
from bloodhound_f14.pipeline import UnsupportedFileType, save_input
from bloodhound_f14.store import delete_document


@pytest.fixture
def data(tmp_path, monkeypatch):
    for name in ("PROCESSED_FILE", "ITEMS_FILE", "MEETINGS_FILE", "FINDINGS_FILE"):
        monkeypatch.setattr(paths, name, tmp_path / f"{name.lower()}.json")
    monkeypatch.setattr(paths, "STORE_DIR", tmp_path / "store")
    monkeypatch.setattr(paths, "TRANSFERS_FILE", tmp_path / "transfers.json")
    monkeypatch.setattr(paths, "CONFLUENCE_DIR", tmp_path / "confluence")
    return tmp_path


def test_finding_survives_while_two_results_remain(data):
    a, b, c = (Item("risk", "Late", date(2026, 1, 1), f"{s}.html") for s in "abc")
    save_items([a, b, c])
    save_findings(
        [
            Finding("duplicate", "General", (a.id, b.id, c.id), "Three times"),
            Finding("duplicate", "General", (a.id, b.id), "Twice"),
        ]
    )
    deletion = delete_document("a.html")
    assert (deletion.items, deletion.findings, deletion.original) == (1, 1, False)
    assert load_findings() == [Finding("duplicate", "General", (b.id, c.id), "Three times")]


def test_invalid_name_and_wrong_type_are_told_apart(data):
    with pytest.raises(UnsupportedFileType):
        save_input("minutes.pdf", b"")
    with pytest.raises(ValueError) as error:
        save_input(".supported.html", b"")  # hidden file: a bad name, not a bad type
    assert not isinstance(error.value, UnsupportedFileType)
    assert not (data / "store").exists()
