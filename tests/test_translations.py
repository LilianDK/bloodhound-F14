"""Protocols written in the UI are translated in both directions, uploaded documents are not."""

from datetime import date

import pytest
from test_api import client, dirs  # noqa: F401

from bloodhound_f14 import translations
from bloodhound_f14.protocol import protocol_html

ANSWERS = {
    "We use one database for all data": "Wir nutzen eine Datenbank für alle Daten",
    "Wir prüfen den Vertrag nächste Woche": "We check the contract next week",
}


@pytest.fixture(autouse=True)
def model(monkeypatch):
    def ask(prompt):
        return ANSWERS.get(prompt.split("<text>\n", 2)[-1].rsplit("\n</text>", 1)[0], "")

    monkeypatch.setattr(translations.worker, "ask", ask)
    translations.worker.refused.clear()


def upload(name, language, text):
    html = protocol_html("Sync", date(2026, 12, 1), "Anna, Bob, Carla", text, language)
    r = client.post("/documents?project=", files={"files": (name, html, "text/html")})
    assert r.status_code == 200


def protocol(name, language):
    r = client.get(f"/documents/{name}/protocol", headers={"X-Language": language})
    assert r.status_code == 200
    return r.json()


@pytest.mark.parametrize(
    ("language", "other", "text"),
    [("en", "de", next(iter(ANSWERS))), ("de", "en", list(ANSWERS)[1])],
)
def test_protocol_in_both_languages(dirs, language, other, text):  # noqa: F811
    upload("sync.html", language, f"## Decisions\n- {text}")
    assert protocol("sync.html", other)["waiting"] == 1
    assert translations.worker.run_once() == 1
    shown = protocol("sync.html", other)
    assert [b["text"] for b in shown["blocks"]] == ["Decisions", ANSWERS[text]]
    assert protocol("sync.html", language)["blocks"][1]["text"] == text
    assert (shown["source"], shown["waiting"], shown["log"][0]["source"]) == (language, 0, language)
    assert translations.worker.run_once() == 0  # a translation does not start another one
    assert text in client.get("/documents/sync.html/original").text

    client.delete("/documents/sync.html")
    translations.worker.run_once()
    assert translations.texts.log("protocol/sync.html") == []


def test_uploaded_documents_are_not_translated(dirs):  # noqa: F811
    html = "<html><body><p>Wir prüfen den Vertrag nächste Woche</p></body></html>"
    client.post("/documents", files={"files": ("page.html", html, "text/html")})
    assert client.get("/documents/page.html/protocol").status_code == 404
    assert translations.worker.run_once() == 0


def test_without_a_model_the_text_waits(dirs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(translations.worker, "ask", lambda prompt: None)
    upload("sync.html", "en", f"- {next(iter(ANSWERS))}")
    assert translations.worker.run_once() == 0
    result = protocol("sync.html", "de")
    assert (result["waiting"], result["blocks"][0]["text"]) == (1, next(iter(ANSWERS)))
