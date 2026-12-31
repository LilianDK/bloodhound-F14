import io
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from bloodhound_f14 import paths
from bloodhound_f14.documents import record_processed
from bloodhound_f14.items import Finding, Item, Meeting, save_findings, save_items, save_meetings

UI = str(Path(paths.__file__).with_name("ui") / "app.py")


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PROCESSED_FILE", tmp_path / "processed.json")
    monkeypatch.setattr(paths, "ITEMS_FILE", tmp_path / "items.json")
    monkeypatch.setattr(paths, "MEETINGS_FILE", tmp_path / "meetings.json")
    monkeypatch.setattr(paths, "FINDINGS_FILE", tmp_path / "findings.json")
    monkeypatch.setattr(paths, "STORE_DIR", tmp_path / "store")
    monkeypatch.setattr(paths, "TRANSFERS_FILE", tmp_path / "transfers.json")
    monkeypatch.setattr(paths, "CONFLUENCE_DIR", tmp_path / "confluence")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")  # refused at once: "not reachable"
    return tmp_path


def _documents_view() -> AppTest:
    at = AppTest.from_file(UI).run()
    at.sidebar.radio[0].set_value("Documents").run()
    return at


def test_documents_empty(data):
    at = _documents_view()
    assert not at.exception
    assert at.info[0].value == "No documents processed yet."


def test_documents_list(data):
    reg = data / "processed.json"
    record_processed("a.pdf", date=datetime(2026, 11, 1), path=reg)
    record_processed(
        "b.html",
        "meeting",
        datetime(2026, 11, 2),
        reg,
        topics=["Database", "Budget"],
        situation=["Kickoff <draft>"],
        complication=[],
        solution=["Use PostgreSQL."],
    )
    at = _documents_view()
    assert not at.exception
    html = at.get("html")[0].proto.body
    for column in (
        "Document name",
        "Date",
        "Type",
        "Topics",
        "Situation",
        "Complication",
        "Solution",
    ):
        assert f"<th>{column}</th>" in html
    assert html.index("b.html") < html.index("a.pdf")  # newest first
    assert '<span class="bh-chip">Database</span>' in html
    assert "<li>Kickoff &lt;draft&gt;</li>" in html  # escaped
    assert (
        html.count('class="bh-empty"') >= 4
    )  # a.pdf has no topics/summary, b.html no complication


def test_timeline_empty(data):
    at = AppTest.from_file(UI).run()
    assert not at.exception
    assert at.info[0].value == "No meetings to show."


def _seed(data, with_conflict: bool):
    save_meetings(
        [
            Meeting("a.html", "Kickoff", date(2026, 11, 3), ("Database",)),
            Meeting("b.html", "Weekly sync", date(2026, 11, 20), ("Database",)),
            Meeting("c.html", "Retro", date(2026, 10, 7), ("Ops",)),
        ],
        data / "meetings.json",
    )
    first = Item("decision", "Use PostgreSQL", date(2026, 11, 3), "a.html", "Database")
    later = Item("decision", "Use MySQL", date(2026, 11, 20), "b.html", "Database")
    save_items(
        [
            Item("risk", "Supplier may be late", date(2026, 11, 3), "a.html", "Database"),
            first,
            later,
            Item("issue", "Server down", date(2026, 10, 7), "c.html", "Ops"),
        ],
        data / "items.json",
    )
    findings = [Finding("duplicate", "Database", (first.id, later.id), "Discussed twice.")]
    if with_conflict:
        findings.append(
            Finding("inconsistency", "Database", (first.id, later.id), "DB choice reversed.")
        )
    save_findings(findings, data / "findings.json")


def test_timeline_shows_inconsistencies_on_top(data):
    _seed(data, with_conflict=True)
    at = AppTest.from_file(UI).run()
    assert not at.exception
    assert at.header[0].value == "Timeline configuration"
    assert at.button_group(key="topics").label == "Topic selection:"
    assert "1 inconsistencies found" in at.error[0].value
    assert any("DB choice reversed." in m.value for m in at.main.markdown)
    conflict_rows = at.dataframe[0].value
    assert list(conflict_rows["Text"]) == ["Use PostgreSQL", "Use MySQL"]
    assert at.expander[0].label == "1 repeated discussions"


def test_timeline_topic_tree_and_months(data):
    _seed(data, with_conflict=False)
    at = AppTest.from_file(UI).run()
    assert not at.exception
    assert at.success[0].value == "No inconsistencies found."
    assert at.button_group(key="topics").options == ["Database", "Ops"]
    assert at.button_group(key="topics").value == ["Database", "Ops"]  # all lanes shown
    html = at.get("iframe")[0].proto.srcdoc
    assert "Database" in html
    assert '"kind": "duplicate"' in html  # findings drawn by the script
    assert "November 2026" in html  # latest month expanded
    assert "▸ 11/26" in html  # collapsed variant of the month (shown after a click)
    # The month -> calendar week list was removed; only "repeated discussions" expands
    assert [e.label for e in at.expander] == ["1 repeated discussions"]
    assert not any(s.value == "By month" for s in at.subheader)


def test_header_and_dark_mode_toggle(data):
    from streamlit import config

    from bloodhound_f14 import theme

    at = AppTest.from_file(UI).run()
    assert "bloodhound" in at.sidebar.markdown[0].value
    assert not at.exception
    assert config.get_option("theme.base") == "dark"  # dark (navy) is the default
    assert config.get_option("theme.backgroundColor") == theme.NAVY
    at.sidebar.toggle(key="dark_mode").set_value(False).run()
    assert config.get_option("theme.base") == "light"
    assert config.get_option("theme.backgroundColor") == theme.WHITE
    assert config.get_option("theme.textColor") == theme.NAVY_DEEP
    at.sidebar.toggle(key="dark_mode").set_value(True).run()
    assert config.get_option("theme.base") == "dark"


def test_intro_text(data):
    from bloodhound_f14.config import settings

    at = AppTest.from_file(UI).run()
    intro = next(m.value for m in at.markdown if "bh-intro" in m.value)
    assert "prototype" in intro
    assert "no connection to a public cloud" in intro.lower()
    assert settings().llm_model in intro  # names the LLM actually configured


def test_sidebar_is_navy():
    from bloodhound_f14 import theme
    from bloodhound_f14.ui import layout

    assert theme.NAVY_DEEP in layout.SIDEBAR_CSS


def test_documents_link_original_and_delete(data):
    from bloodhound_f14.store import store_original

    reg = data / "processed.json"
    record_processed("a.html", "meeting", datetime(2026, 11, 1), reg)
    record_processed("b.html", "meeting", datetime(2026, 11, 2), reg)
    store_original("a.html", b"<p>original</p>")
    at = _documents_view()
    html = at.get("html")[0].proto.body
    assert 'href="http://localhost:8000/documents/a.html/original"' in html
    assert "<b>b.html</b>" in html  # no original stored, no link

    at.selectbox(key="doc_pick").set_value("a.html").run()
    next(b for b in at.button if b.label == "🗑 Delete").click().run()
    # the confirmation dialog asks first; nothing is deleted yet
    assert [b.label for b in at.button][-2:] == ["Delete", "Cancel"]
    assert (data / "store" / "a.html").exists()


def test_upload_to_api_builds_multipart(monkeypatch):
    from bloodhound_f14.ui import api_client

    sent = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"processed": ["x.html"], "findings": []}'

    def fake_urlopen(req, timeout):
        sent["url"], sent["body"] = req.full_url, req.data
        sent["type"] = req.headers["Content-type"]
        return Resp()

    monkeypatch.setattr(api_client.urllib.request, "urlopen", fake_urlopen)
    assert api_client.upload_to_api([("x.html", b"<p>hi</p>")])["processed"] == ["x.html"]
    assert sent["url"].endswith("/documents?project=")
    assert b'filename="x.html"' in sent["body"] and b"<p>hi</p>" in sent["body"]
    assert sent["type"].startswith("multipart/form-data; boundary=")


def test_new_meeting_saves_protocol_when_api_is_down(data, monkeypatch):
    import urllib.error
    import urllib.request

    def down(*a, **kw):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", down)
    at = AppTest.from_file(UI).run()
    at.sidebar.radio[0].set_value("New meeting").run()
    assert at.title[0].value == "New meeting protocol"
    assert "## Decisions" in at.text_area[0].value
    at.text_input[0].set_value("Architecture sync")
    at.text_area[0].set_value("## Decisions\n- Use MySQL.")
    at.button[0].click().run()
    assert not at.exception
    stored = list((data / "store").iterdir())
    assert len(stored) == 1 and stored[0].name.endswith("-architecture-sync.html")
    assert "<li>Use MySQL.</li>" in stored[0].read_text()
    assert (data / "confluence" / stored[0].name).exists()
    assert "did not answer" in at.warning[0].value


def test_sidebar_does_not_show_llm(data):
    at = AppTest.from_file(UI).run()
    text = " ".join(m.value for m in at.sidebar.markdown)
    assert "LLM" not in text and "llama3.1" not in text and "reachable" not in text


def test_delete_goes_through_the_api(monkeypatch):
    from bloodhound_f14.ui import api_client

    sent = {}

    def fake_urlopen(req, timeout):
        sent.update(url=req.full_url, method=req.method)
        return io.BytesIO(b'{"document": "a b.html"}')

    monkeypatch.setattr(api_client.urllib.request, "urlopen", fake_urlopen)
    assert api_client.delete_via_api("a b.html") == {"document": "a b.html"}
    assert sent == {"url": "http://localhost:8000/documents/a%20b.html", "method": "DELETE"}


def _docsi_view(monkeypatch, status, send=None) -> AppTest:
    from bloodhound_f14.ui import api_client

    monkeypatch.setattr(api_client, "docsi_status", lambda: status)
    monkeypatch.setattr(api_client, "send_to_docsi", send)
    monkeypatch.delitem(sys.modules, "bloodhound_f14.ui.docsi_page", raising=False)
    at = AppTest.from_file(UI).run()
    at.sidebar.radio[0].set_value("Send to docsi").run()
    assert not at.exception
    return at


def test_docsi_not_configured(data, monkeypatch):
    at = _docsi_view(monkeypatch, {"configured": False, "projects": [], "error": ""})
    assert "DOCSI_URL" in at.info[0].value


def test_docsi_choose_send_and_retry(data, monkeypatch):
    from bloodhound_f14.transfers import DocsiProject, Transfer, record_transfers

    _seed(data, with_conflict=True)
    calls = []

    def send(source, project_id, item_ids):
        ok = bool(calls)  # the first attempt fails
        calls.append((source, project_id, item_ids))
        shop = DocsiProject("p1", "Shop")
        now = datetime(2026, 12, 1)
        record_transfers(Transfer(i, source, shop, ok, now, "docsi is down") for i in item_ids)
        return {"sent": ok, "count": len(item_ids), "error": "" if ok else "docsi is down"}

    status = {"configured": True, "projects": [{"id": "p1", "name": "Shop"}], "error": ""}
    at = _docsi_view(monkeypatch, status, send)
    at.selectbox(key="docsi_meeting").set_value("a.html").run()
    assert [(c.label.split(":")[0], c.value) for c in at.checkbox] == [
        ("**Decision", True),
        ("**Risk", False),
    ]
    assert any("DB choice reversed" in c.value for c in at.caption)

    at.button[0].click().run()
    assert not at.exception
    assert any("Not transferred yet" in m.value for m in at.main.markdown)
    assert not at.checkbox[0].value  # it is offered as a retry instead
    next(b for b in at.button if b.label == "Retry").click().run()
    assert not at.exception
    assert calls[0] == calls[1] and calls[0][:2] == ("a.html", "p1")
    assert at.success[0].value == "Sent 1 result(s) to Shop."
    assert not any(b.label == "Retry" for b in at.button)
    assert any("✓ Sent 2026-12-01" in c.value for c in at.caption)


def _in_project(name, *documents, docsi=None):
    from bloodhound_f14.projects import assign_documents, create_project
    from bloodhound_f14.transfers import DocsiProject, save_docsi_projects

    if docsi:
        save_docsi_projects([DocsiProject(docsi, docsi)])
    project = create_project(name, docsi or "")
    assign_documents(documents, project.id)
    return project.id


def test_project_choice_filters_every_view(data):
    _seed(data, with_conflict=True)
    for name in ("a.html", "b.html", "c.html"):
        record_processed(name, "meeting", datetime(2026, 11, 1))
    shop = _in_project("Shop", "a.html", "b.html")
    at = AppTest.from_file(UI).run()
    select = at.sidebar.selectbox(key="project")
    assert select.options == ["Shop", "No project"]  # c.html has none and stays reachable
    assert at.button_group(key=f"topics-{shop}").options == ["🚨 Database"]
    assert "1 inconsistencies found" in at.error[0].value
    select.set_value("").run()
    assert at.button_group(key="topics").options == ["Ops"]
    assert not at.error
    at.sidebar.radio[0].set_value("Documents").run()
    assert at.selectbox(key="doc_pick").options == ["c.html"]
    assert not at.exception


def test_docsi_target_is_the_linked_project(data, monkeypatch):
    _seed(data, with_conflict=False)
    status = {
        "configured": True,
        "projects": [{"id": "p1", "name": "Shop"}, {"id": "p2", "name": "Other"}],
        "error": "",
    }
    pid = _in_project("Web", "a.html")
    at = _docsi_view(monkeypatch, status)
    assert "not linked" in at.info[0].value and not at.checkbox
    from bloodhound_f14.projects import update_project
    from bloodhound_f14.transfers import DocsiProject, save_docsi_projects

    save_docsi_projects([DocsiProject("p2", "Other")])
    update_project(pid, "Web", "p2")
    at.run()
    target = at.selectbox(key=f"docsi_project-{pid}")
    assert target.options == ["Other"] and target.disabled
    assert at.selectbox(key=f"docsi_meeting-{pid}").options == ["2026-11-03 Kickoff"]


def test_projects_page_creates_and_moves(data, monkeypatch):
    import urllib.error
    import urllib.request

    from fastapi.testclient import TestClient

    from bloodhound_f14.api import app, get_classifier

    class NoLinks:
        def analyze(self, items, meetings):
            return []

    monkeypatch.setitem(app.dependency_overrides, get_classifier, NoLinks)
    monkeypatch.delenv("DOCSI_URL", raising=False)
    client = TestClient(app)

    def urlopen(req, timeout):  # the real API, without a server
        path = req.full_url.removeprefix("http://localhost:8000")
        answer = client.request(req.method, path, content=req.data, headers=dict(req.headers))
        if answer.is_error:
            raise urllib.error.HTTPError(
                path, answer.status_code, "", {}, io.BytesIO(answer.content)
            )
        return io.BytesIO(answer.content)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    _seed(data, with_conflict=True)
    for name in ("a.html", "b.html", "c.html"):
        record_processed(name, "meeting", datetime(2026, 11, 1))
    at = AppTest.from_file(UI).run()
    at.sidebar.radio[0].set_value("Projects").run()
    at.text_input[0].set_value("Shop")
    next(b for b in at.button if b.label == "Create").click().run()
    assert at.success[0].value == "Created Shop."
    assert at.sidebar.selectbox(key="project").options == ["Shop", "No project"]
    at.multiselect[0].set_value(["a.html", "b.html"]).run()
    next(b for b in at.button if b.label == "Move (2)").click().run()
    assert not at.exception
    assert at.success[0].value == "Moved 2 document(s) to Shop."

    at.text_input[0].set_value("shop")  # the reason of a refusal is shown
    next(b for b in at.button if b.label == "Create").click().run()
    assert "already a project" in at.error[0].value


def test_prototype_banner_on_every_view(data):
    at = AppTest.from_file(UI).run()
    for view in at.sidebar.radio[0].options:
        at.sidebar.radio[0].set_value(view).run()
        assert not at.exception
        assert any(
            "DIES IST EIN PROTOTYP UND KEINE VOLLWERTIGE ANWENDUNG." in m.value for m in at.markdown
        ), view
