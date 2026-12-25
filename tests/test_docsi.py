import json
from datetime import date

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from bloodhound_f14 import docsi, paths
from bloodhound_f14.api import app
from bloodhound_f14.items import Finding, Item, Meeting, save_findings, save_items, save_meetings
from bloodhound_f14.store import delete_document
from bloodhound_f14.transfers import Project, load_transfers, save_projects

client = TestClient(app)
DECISION = Item("decision", "Use PostgreSQL", date(2026, 11, 3), "a.html", "DB", "We take PG.")
RISK = Item("risk", "Late supplier", date(2026, 11, 3), "a.html", "DB")
TASK = Item("action_item", "Call supplier", date(2026, 11, 3), "a.html", "DB")
OTHER = Item("decision", "Use MySQL", date(2026, 11, 9), "b.html", "DB")


class FakeDocsi:
    """Stands in for the docsi server; `status` None = not reachable."""

    def __init__(self):
        self.status, self.requests, self.during = 200, [], lambda: None

    def __call__(self, method, url, json=None, headers=None, timeout=None):
        self.requests.append((method, url, json, headers))
        self.during()
        if self.status is None:
            raise httpx.ConnectError("refused")
        answer = {"projects": [{"id": "p1", "name": "Shop"}]} if method == "GET" else {}
        return httpx.Response(self.status, json=answer, request=httpx.Request(method, url))


@pytest.fixture
def server(tmp_path, monkeypatch):
    for name in ("PROCESSED", "ITEMS", "MEETINGS", "FINDINGS", "TRANSFERS", "DOCSI_PROJECTS"):
        monkeypatch.setattr(paths, f"{name}_FILE", tmp_path / f"{name.lower()}.json")
    monkeypatch.setattr(paths, "STORE_DIR", tmp_path / "store")
    monkeypatch.setattr(paths, "CONFLUENCE_DIR", tmp_path / "confluence")
    monkeypatch.setenv("DOCSI_URL", "http://docsi:8770/")
    monkeypatch.setenv("DOCSI_API_KEY", "s3cret")
    save_items([DECISION, RISK, TASK, OTHER])
    save_meetings([Meeting("a.html", "Kickoff", date(2026, 11, 3))])
    save_findings([Finding("inconsistency", "DB", (DECISION.id, OTHER.id), "DB choice reversed.")])
    fake = FakeDocsi()
    monkeypatch.setattr(docsi.httpx, "request", fake)
    return fake


def _send(*items, project="p1"):
    body = {"source": "a.html", "project_id": project, "item_ids": [i.id for i in items]}
    return client.post("/docsi/send", json=body)


def test_off_without_url(server, monkeypatch):
    monkeypatch.delenv("DOCSI_URL")
    assert client.get("/docsi").json() == {"configured": False, "projects": [], "error": ""}
    assert _send(DECISION).status_code == 400
    assert server.requests == []


def test_send_chosen_results(server):
    assert client.get("/docsi").json()["projects"] == [{"id": "p1", "name": "Shop"}]
    assert _send(DECISION, RISK).json() == {"sent": True, "count": 2, "error": ""}
    method, url, body, headers = server.requests[-1]
    assert (method, url) == ("POST", "http://docsi:8770/api/intake/p1")
    assert headers == {"Authorization": "Bearer s3cret", "X-Docsi": "1"}
    assert body["meeting"] == {"source": "a.html", "title": "Kickoff"}
    assert body["current"] == [DECISION.id, RISK.id]  # without the action item
    first, second = body["items"]
    assert (first["term"], first["text"]) == ("decision", "Use PostgreSQL")
    assert first["quote"] == "We take PG." and first["warning"] == "DB choice reversed."
    assert second["warning"] == ""
    assert [(t.item_id, t.sent) for t in load_transfers()] == [(DECISION.id, True), (RISK.id, True)]


@pytest.mark.parametrize(
    ("status", "message"), [(None, "not reachable"), (403, "refused the key"), (302, "302")]
)
def test_failure_is_kept_and_can_be_retried(server, status, message):
    client.get("/docsi")
    server.status = status
    result = _send(DECISION).json()
    assert result["sent"] is False and message in result["error"]
    assert "s3cret" not in json.dumps(result) + paths.TRANSFERS_FILE.read_text()
    assert [t.sent for t in load_transfers()] == [False]
    offline = client.get("/docsi").json()  # the last known projects stay available
    assert offline["projects"] == [{"id": "p1", "name": "Shop"}] and message in offline["error"]

    server.status = 200
    assert _send(DECISION).json()["sent"] is True
    assert [t.sent for t in load_transfers()] == [True]  # replaced, not added


def test_many_results_are_sent_in_portions(server, monkeypatch):
    save_projects([Project("p1", "Shop")])
    monkeypatch.setattr(docsi, "MAX_ITEMS", 1)
    assert _send(DECISION, RISK).json()["sent"] is True
    assert [len(r[2]["items"]) for r in server.requests] == [1, 1]
    assert all(len(r[2]["current"]) == 2 for r in server.requests)


def test_refuses_what_does_not_fit(server):
    save_projects([Project("p1", "Shop")])
    assert _send(TASK).status_code == 400  # action items stay in bloodhound
    assert _send(OTHER).status_code == 400  # result of another meeting
    assert _send().status_code == 400
    assert _send(DECISION, project="../x").status_code == 400
    assert server.requests == [] and load_transfers() == []


def test_deleted_meeting_leaves_no_transfer(server):
    save_projects([Project("p1", "Shop")])
    _send(DECISION)
    delete_document("a.html")
    assert load_transfers() == []

    save_items([DECISION])
    save_meetings([Meeting("a.html", "Kickoff", date(2026, 11, 3))])
    server.during = lambda: delete_document("a.html")  # deleted while docsi is answering
    assert _send(DECISION).json()["sent"] is True
    assert load_transfers() == []


def test_new_analysis_forgets_only_changed_results(server):
    from bloodhound_f14.transfers import drop_transfers

    save_projects([Project("p1", "Shop")])
    _send(DECISION, RISK)
    drop_transfers("a.html", keep={DECISION.id})
    assert [t.item_id for t in load_transfers()] == [DECISION.id]
