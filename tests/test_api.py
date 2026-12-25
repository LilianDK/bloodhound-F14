import json

import pytest

pytest.importorskip("fastapi")
from datetime import date

from fastapi.testclient import TestClient

from bloodhound_f14 import paths
from bloodhound_f14.api import app, get_classifier
from bloodhound_f14.classify import Classification
from bloodhound_f14.documents import load_processed
from bloodhound_f14.items import Finding, Item, load_findings, load_items, load_meetings

client = TestClient(app)


class FakeClassifier:
    def classify(
        self, text: str, source: str = "", fallback_date=None, known_topics=None
    ) -> Classification:
        items = [Item("decision", f"Decided in {source}", date(2026, 11, 20), source, "Database")]
        return Classification(["Database"], True, 0.8, "test", date(2026, 11, 20), items)

    def analyze(self, items, meetings):
        ids = tuple(sorted(i.id for i in items))
        return [Finding("inconsistency", "Database", ids, "Contradiction")] if len(ids) > 1 else []


app.dependency_overrides[get_classifier] = FakeClassifier
HTML = "<html><body><div id='main-content'><p>Hello world</p></div></body></html>"


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    src = tmp_path / "input" / "confluence"
    (src / "space").mkdir(parents=True)
    (src / "a.html").write_text(HTML)
    (src / "space" / "b.html").write_text(HTML)
    (src / ".gitkeep").write_text("")
    monkeypatch.setattr(paths, "CONFLUENCE_DIR", src)
    monkeypatch.setattr(paths, "CONFLUENCE_OUTPUT_DIR", tmp_path / "output" / "confluence")
    monkeypatch.setattr(paths, "PROCESSED_FILE", tmp_path / "data" / "processed.json")
    monkeypatch.setattr(paths, "ITEMS_FILE", tmp_path / "data" / "items.json")
    monkeypatch.setattr(paths, "MEETINGS_FILE", tmp_path / "data" / "meetings.json")
    monkeypatch.setattr(paths, "FINDINGS_FILE", tmp_path / "data" / "findings.json")
    monkeypatch.setattr(paths, "STORE_DIR", tmp_path / "data" / "store")
    monkeypatch.setattr(paths, "TRANSFERS_FILE", tmp_path / "data" / "transfers.json")
    return tmp_path


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_extract_upload():
    r = client.post("/extract", files={"file": ("page.html", HTML, "text/html")})
    assert r.status_code == 200
    assert r.json() == {"name": "page.html", "title": "page", "text": "Hello world"}


def test_extract_rejects_non_html():
    r = client.post("/extract", files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 415


def test_process_confluence_folder(dirs):
    assert client.get("/confluence").json() == ["a.html", "space/b.html"]
    r = client.post("/confluence/process")
    assert r.status_code == 200
    assert r.json()["processed"] == ["a.html", "space/b.html"]
    out = dirs / "output" / "confluence"
    assert (out / "a.txt").read_text() == "a\n\nHello world\n"
    assert (out / "space" / "b.txt").exists()
    docs = load_processed(dirs / "data" / "processed.json")
    assert {d.name for d in docs} == {"a.html", "b.html"}
    assert {d.type for d in docs} == {"meeting"}
    meta = json.loads((out / "a.json").read_text())
    assert meta["topics"] == ["Database"]
    assert meta["is_meeting_documentation"] is True
    assert meta["items"] == [
        {
            "type": "decision",
            "text": "Decided in a.html",
            "date": "2026-11-20",
            "topic": "Database",
            "quote": "",
        }
    ]
    assert r.json()["findings"][0]["kind"] == "inconsistency"
    assert load_findings(dirs / "data" / "findings.json")[0].explanation == "Contradiction"
    assert client.get("/findings").json()[0]["topic"] == "Database"
    assert client.post("/analyze").json()[0]["explanation"] == "Contradiction"
    items = load_items(dirs / "data" / "items.json")
    assert sorted(i.source for i in items) == ["a.html", "b.html"]

    # Re-processing replaces items of the same document instead of duplicating them
    client.post("/confluence/process")
    assert len(load_items(dirs / "data" / "items.json")) == 2
    meetings = load_meetings(dirs / "data" / "meetings.json")
    assert sorted(m.source for m in meetings) == ["a.html", "b.html"]
    assert meetings[0].date == date(2026, 11, 20)


def test_process_without_classification(dirs):
    client.post("/confluence/process", params={"classify": False})
    assert not (dirs / "output" / "confluence" / "a.json").exists()
    docs = load_processed(dirs / "data" / "processed.json")
    assert {d.type for d in docs} == {"confluence"}


def test_classify_endpoint():
    r = client.post("/classify", json={"text": "Hello team"})
    assert r.json()["topics"] == ["Database"]
    assert r.json()["is_meeting_documentation"] is True
    assert r.json()["items"][0]["type"] == "decision"


def test_originals_are_stored_and_can_be_opened(dirs):
    client.post("/confluence/process")
    assert (dirs / "data" / "store" / "b.html").read_text() == HTML
    r = client.get("/documents/a.html/original")
    assert r.status_code == 200 and r.text == HTML
    assert r.headers["content-type"].startswith("text/html")
    assert client.get("/documents/missing.html/original").status_code == 404


def test_upload_processes_only_the_new_files(dirs):
    r = client.post(
        "/documents",
        files=[("files", ("new.html", HTML, "text/html")), ("files", ("x.htm", HTML, "text/html"))],
    )
    assert r.status_code == 200, r.text
    assert r.json()["processed"] == ["new.html", "x.htm"]
    assert (dirs / "input" / "confluence" / "new.html").exists()
    assert (dirs / "data" / "store" / "x.htm").exists()
    assert {d.name for d in load_processed(dirs / "data" / "processed.json")} == {
        "new.html",
        "x.htm",
    }
    bad = client.post("/documents", files=[("files", ("a.pdf", b"%PDF", "application/pdf"))])
    assert bad.status_code == 415


def test_delete_document_removes_its_results(dirs):
    client.post("/confluence/process")
    r = client.delete("/documents/a.html")
    assert r.status_code == 200
    assert r.json() == {
        "document": "a.html",
        "original": True,
        "items": 1,
        "meetings": 1,
        "findings": 1,
    }
    assert not (dirs / "input" / "confluence" / "a.html").exists()
    assert not (dirs / "output" / "confluence" / "a.txt").exists()
    assert [i.source for i in load_items(dirs / "data" / "items.json")] == ["b.html"]
    assert [m.source for m in load_meetings(dirs / "data" / "meetings.json")] == ["b.html"]
    assert load_findings(dirs / "data" / "findings.json") == []
    assert [d.name for d in load_processed(dirs / "data" / "processed.json")] == ["b.html"]
    assert client.get("/documents/a.html/original").status_code == 404
    assert client.delete("/documents/..%2Fx").status_code in (400, 404)


def test_health_and_llm(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "mistral")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    monkeypatch.setenv("BLOODHOUND_EXTRACTOR_URL", "http://other:9000/extract")
    health = client.get("/health").json()
    assert health["model"] == "mistral" and health["extractor"] == "http://other:9000/extract"
    llm = client.get("/llm").json()
    assert llm["model"] == "mistral" and llm["reachable"] is False
