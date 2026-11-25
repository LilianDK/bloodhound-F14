from datetime import datetime
from pathlib import Path

from bloodhound_f14.documents import load_processed, record_processed


def test_empty_registry(tmp_path: Path):
    assert load_processed(tmp_path / "processed.json") == []


def test_record_and_load_newest_first(tmp_path: Path):
    reg = tmp_path / "data" / "processed.json"
    record_processed("input/minutes.PDF", date=datetime(2026, 11, 1, 9, 0), path=reg)
    record_processed("input/plan.docx", "meeting notes", datetime(2026, 11, 2), path=reg)
    record_processed("input/README", date=datetime(2026, 10, 1), path=reg)

    docs = load_processed(reg)
    assert [d.name for d in docs] == ["plan.docx", "minutes.PDF", "README"]
    assert [d.type for d in docs] == ["meeting notes", "pdf", "unknown"]


def test_record_replaces_same_name_and_keeps_summary(tmp_path):
    reg = tmp_path / "processed.json"
    record_processed("a.html", "other", datetime(2026, 1, 1), reg)
    record_processed("a.html", "meeting", datetime(2026, 1, 2), reg, ("DB",), ["S"], ["C"], ["Sol"])
    (doc,) = load_processed(reg)
    assert doc.type == "meeting" and doc.topics == ("DB",)
    assert (doc.situation, doc.complication, doc.solution) == (("S",), ("C",), ("Sol",))
