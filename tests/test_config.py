import json
from pathlib import Path
from types import SimpleNamespace

from bloodhound_f14 import extract
from bloodhound_f14.config import settings
from bloodhound_f14.extract import BuiltinExtractor, HttpExtractor, get_extractor
from bloodhound_f14.llm import llm_status


def test_defaults(monkeypatch):
    for var in (
        "LLM_PROVIDER",
        "LLM_URL",
        "LLM_MODEL",
        "LLM_API_KEY",
        "OLLAMA_HOST",
        "OLLAMA_MODEL",
        "BLOODHOUND_EXTRACTOR_URL",
        "BLOODHOUND_API_URL",
        "BLOODHOUND_API_PUBLIC_URL",
    ):
        monkeypatch.delenv(var, raising=False)
    s = settings()
    assert s.llm_provider == "ollama" and s.llm_model == "llama3.1"
    assert s.llm_url == "http://localhost:11434" and s.llm_api_key == ""
    assert s.extractor_url == "" and s.api_url == s.public_api_url == "http://localhost:8000"


def test_public_api_url_defaults_to_api_url(monkeypatch):
    monkeypatch.setenv("BLOODHOUND_API_URL", "http://api:8000/")
    monkeypatch.delenv("BLOODHOUND_API_PUBLIC_URL", raising=False)
    assert settings().public_api_url == "http://api:8000"


def test_extractor_is_chosen_by_one_variable(monkeypatch):
    monkeypatch.delenv("BLOODHOUND_EXTRACTOR_URL", raising=False)
    assert isinstance(get_extractor(), BuiltinExtractor)
    monkeypatch.setenv("BLOODHOUND_EXTRACTOR_URL", "http://other:9000/extract")
    ex = get_extractor()
    assert isinstance(ex, HttpExtractor) and ex.url == "http://other:9000/extract"


def test_http_extractor_posts_file(tmp_path: Path, monkeypatch):
    page = tmp_path / "minutes.html"
    page.write_text("<p>hello</p>")
    sent = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"text": "hello", "title": "Minutes"}).encode()

    def fake_urlopen(req, timeout):
        sent.update(url=req.full_url, body=req.data)
        return Resp()

    monkeypatch.setattr(extract.urllib.request, "urlopen", fake_urlopen)
    result = HttpExtractor("http://other:9000/extract")(page)
    assert (result.name, result.title, result.text) == ("minutes.html", "Minutes", "hello")
    assert sent["url"] == "http://other:9000/extract"
    assert b'name="file"; filename="minutes.html"' in sent["body"]


def test_llm_status_with_fake_client(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1")
    listed = SimpleNamespace(models=[SimpleNamespace(model="llama3.1:latest")])
    ok = llm_status(SimpleNamespace(list=lambda: listed))
    assert ok.reachable and ok.model_available and ok.model == "llama3.1"
    missing = llm_status(SimpleNamespace(list=lambda: SimpleNamespace(models=[])))
    assert missing.reachable and not missing.model_available

    def boom():
        raise ConnectionError("refused")

    down = llm_status(SimpleNamespace(list=boom))
    assert not down.reachable and "refused" in down.error


def test_context_and_language(monkeypatch):
    monkeypatch.delenv("LLM_CONTEXT", raising=False)
    monkeypatch.delenv("RESULT_LANGUAGE", raising=False)
    assert (settings().llm_context, settings().result_language) == (8192, "")
    monkeypatch.setenv("LLM_CONTEXT", "16384")
    monkeypatch.setenv("RESULT_LANGUAGE", "German")
    assert (settings().llm_context, settings().result_language) == (16384, "German")
