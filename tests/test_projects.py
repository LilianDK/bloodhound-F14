"""Projects keep documents, results and findings apart and decide where results are sent."""

from datetime import date, datetime
from typing import ClassVar

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from bloodhound_f14 import docsi, paths
from bloodhound_f14.api import app, get_classifier
from bloodhound_f14.classify import Classification
from bloodhound_f14.documents import record_processed
from bloodhound_f14.items import (
    Finding,
    Item,
    Meeting,
    load_findings,
    load_items,
    save_findings,
    save_items,
    save_meetings,
)
from bloodhound_f14.projects import document_projects, load_projects, project_of
from bloodhound_f14.transfers import DocsiProject, save_docsi_projects

DAY = date(2026, 11, 20)
client = TestClient(app)


class FakeClassifier:
    """Finds one result per document and links all results it is given."""

    seen: ClassVar[list[list[str]]] = []  # sources of every analysis

    def classify(self, text, source="", fallback_date=None, known_topics=None):
        items = [Item("decision", f"Decided in {source}", DAY, source, f"known: {known_topics}")]
        return Classification(["DB"], True, 0.8, "test", DAY, items)

    def analyze(self, items, meetings):
        self.seen.append(sorted(i.source for i in items))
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
    monkeypatch.setitem(app.dependency_overrides, get_classifier, FakeClassifier)
    monkeypatch.setattr(FakeClassifier, "seen", [])


def _create(name, docsi_id=""):
    return client.post("/projects", json={"name": name, "docsi_id": docsi_id})


def _upload(*names, project=None):
    files = [("files", (n, f"<p>{n}</p>", "text/html")) for n in names]
    params = {} if project is None else {"project": project}
    return client.post("/documents", files=files, params=params)


def _assign(project_id, *names):
    return client.post("/projects/assign", json={"documents": names, "project_id": project_id})


def _linked_sources():
    source = {i.id: i.source for i in load_items()}
    return [sorted(source[i] for i in f.item_ids) for f in load_findings()]


def test_create_rename_link_and_names():
    save_docsi_projects([DocsiProject("d1", "Shop docs")])
    shop = _create("  Web   shop ", "d1").json()
    assert (shop["name"], shop["docsi"]) == ("Web shop", {"id": "d1", "name": "Shop docs"})
    for name in ("WEB SHOP", " ", "no project", "x" * 101):
        assert _create(name).status_code == 400
    assert _create("Other", "unknown").status_code == 400

    save_docsi_projects([])  # the key lost access: the link stays when only the name changes
    url = f"/projects/{shop['id']}"
    assert client.put(url, json={"name": "Shop", "docsi_id": "d1"}).json()["docsi"]["id"] == "d1"
    assert client.put(url, json={"name": "Shop"}).json()["docsi"] is None
    assert client.put("/projects/nope", json={"name": "x"}).status_code == 404
    assert [p.name for p in load_projects()] == ["Shop"]


def test_projects_are_analyzed_separately():
    a, b = _create("A").json()["id"], _create("B").json()["id"]
    _upload("a1.html", "a2.html", project=a)
    _upload("b1.html", "b2.html", project=b)
    assert FakeClassifier.seen == [["a1.html", "a2.html"], ["b1.html", "b2.html"]]
    assert _linked_sources() == [["a1.html", "a2.html"], ["b1.html", "b2.html"]]
    topics = {i.source: i.topic for i in load_items()}
    assert topics["b1.html"] == "known: []"  # topics of A are not suggested in B
    client.post("/analyze", params={"project": a})
    assert FakeClassifier.seen[2:] == [["a1.html", "a2.html"]]
    assert sorted(_linked_sources()) == [["a1.html", "a2.html"], ["b1.html", "b2.html"]]


def test_documents_without_a_project_are_kept_and_can_be_moved():
    _upload("a.html", "b.html", "c.html")
    assert _linked_sources() == [["a.html", "b.html", "c.html"]]
    pid = _create("A").json()["id"]
    assert _assign(pid, "a.html").status_code == 200
    assert _linked_sources() == [["b.html", "c.html"]]  # nothing links across projects
    _assign(pid, "b.html")
    assert _linked_sources() == []
    client.post("/analyze", params={"project": pid})
    assert _linked_sources() == [["a.html", "b.html"]]
    assert _assign("nope", "a.html").status_code == 404
    assert _assign(pid, "unknown.html").status_code == 404

    client.delete(f"/projects/{pid}")
    assert load_projects() == [] and len(load_items()) == 3


def test_upload_never_replaces_a_document_of_another_project():
    a, b = _create("A").json()["id"], _create("B").json()["id"]
    _upload("x.html", project=a)
    answer = _upload("new.html", "x.html", project=b)
    assert answer.status_code == 409 and "already exists in A" in answer.json()["detail"]
    assert not (paths.STORE_DIR / "new.html").exists()  # all or nothing
    assert _upload("x.html", project="").status_code == 409
    assert _upload("x.html", project=a).status_code == 200
    assert _upload("x.html").status_code == 200  # no project given: it stays where it is
    assert project_of("x.html").id == a
    assert _upload("y.html", project="nope").status_code == 404


def test_deleted_document_leaves_its_project():
    pid = _create("A").json()["id"]
    _upload("x.html", project=pid)
    client.delete("/documents/x.html")
    assert document_projects() == {}


def test_results_only_go_to_the_linked_docsi_project(monkeypatch):
    monkeypatch.setenv("DOCSI_URL", "http://docsi")
    sent = []
    monkeypatch.setattr(docsi, "_request", lambda method, path, body: sent.append(path))
    save_docsi_projects([DocsiProject("d1", "Shop"), DocsiProject("d2", "Other")])
    item = Item("decision", "Use PG", DAY, "a.html", "DB")
    save_items([item])
    save_meetings([Meeting("a.html", "Kickoff", DAY)])
    save_findings([])
    record_processed("a.html", "meeting", datetime(2026, 11, 20))
    pid = _create("A").json()["id"]
    _assign(pid, "a.html")

    def send(target):
        body = {"source": "a.html", "project_id": target, "item_ids": [item.id]}
        return client.post("/docsi/send", json=body).status_code

    assert send("d1") == 400  # not linked yet
    client.put(f"/projects/{pid}", json={"name": "A", "docsi_id": "d1"})
    assert send("d2") == 400
    assert send("d1") == 200
    assert sent == ["/api/intake/d1"]
