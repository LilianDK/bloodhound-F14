"""Changes made while an analysis is running must survive it."""

from datetime import date

import pytest

from bloodhound_f14 import paths
from bloodhound_f14.classify import Classification
from bloodhound_f14.documents import load_processed
from bloodhound_f14.items import Finding, Item, load_findings, load_items, load_meetings
from bloodhound_f14.pipeline import process_pages, save_input
from bloodhound_f14.store import delete_document

DAY = date(2026, 11, 20)


class Classifier:
    """Fake LLM that runs `during[source]` while it "thinks" about a document."""

    def __init__(self, **during):
        self.during = during

    def classify(self, text, source="", fallback_date=None, known_topics=None):
        self.during.pop(source.removesuffix(".html"), lambda: None)()
        items = [Item("decision", f"{source}: {text}", DAY, source, "DB")]
        return Classification(["DB"], True, 0.8, "test", DAY, items)

    def analyze(self, items, meetings):
        self.during.pop("analyze", lambda: None)()
        ids = tuple(i.id for i in items)
        return [Finding("duplicate", "DB", ids, "Same")] if len(ids) > 1 else []


@pytest.fixture(autouse=True)
def dirs(tmp_path, monkeypatch):
    for name in ("PROCESSED", "ITEMS", "MEETINGS", "FINDINGS", "TRANSFERS"):
        monkeypatch.setattr(paths, f"{name}_FILE", tmp_path / f"{name.lower()}.json")
    monkeypatch.setattr(paths, "STORE_DIR", tmp_path / "store")
    monkeypatch.setattr(paths, "CONFLUENCE_DIR", tmp_path / "confluence")
    monkeypatch.setattr(paths, "CONFLUENCE_OUTPUT_DIR", tmp_path / "output")
    monkeypatch.delenv("BLOODHOUND_EXTRACTOR_URL", raising=False)


def _page(name, text="text"):
    return save_input(name, f"<p>{text}</p>".encode())


def _sources():
    return sorted(i.source for i in load_items())


def test_second_analysis_is_not_overwritten():
    second = _page("b.html")
    process_pages([_page("a.html")], Classifier(a=lambda: process_pages([second], Classifier())))
    assert _sources() == ["a.html", "b.html"]
    assert sorted(m.source for m in load_meetings()) == ["a.html", "b.html"]
    assert len(load_findings()[0].item_ids) == 2


def test_deleted_documents_stay_deleted():
    process_pages([_page("old.html")], Classifier())
    pages = [_page("a.html"), _page("b.html"), _page("c.html")]

    def delete_three():  # an old one, the one being processed and one still waiting
        for name in ("old.html", "a.html", "b.html"):
            delete_document(name)

    outcome = process_pages(pages, Classifier(a=delete_three))
    assert outcome.processed == ["c.html"]
    assert _sources() == ["c.html"] == [d.name for d in load_processed()]
    assert not (paths.STORE_DIR / "a.html").exists()


def test_replaced_document_keeps_the_new_results():
    page = _page("a.html", "old")
    replace = lambda: process_pages([_page("a.html", "new")], Classifier())
    process_pages([page], Classifier(a=replace))
    assert [i.text for i in load_items()] == ["a.html: new"]


def test_findings_do_not_point_to_deleted_results():
    pages = [_page("a.html"), _page("b.html")]
    outcome = process_pages(pages, Classifier(analyze=lambda: delete_document("a.html")))
    assert outcome.findings == load_findings() == []
