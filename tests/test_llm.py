"""Connecting a local LLM: provider choice, OpenAI-compatible client, public cloud guard."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from bloodhound_f14.classify import Classifier
from bloodhound_f14.config import settings
from bloodhound_f14.llm import OpenAICompatibleClient, check_local, llm_client, llm_status


@pytest.fixture
def clean_env(monkeypatch):
    for var in (
        "LLM_PROVIDER",
        "LLM_URL",
        "LLM_MODEL",
        "LLM_API_KEY",
        "LLM_VERIFY_TLS",
        "SSL_CERT_FILE",
        "OLLAMA_HOST",
        "OLLAMA_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)
    return monkeypatch


class FakeServer:
    """A tiny OpenAI-compatible server. `reject_schema` mimics servers without JSON schemas."""

    def __init__(self, reject_schema=False, fenced=False):
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, payload):
                body = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                outer.requests.append(
                    {"path": self.path, "auth": self.headers.get("Authorization")}
                )
                self._send(200, {"data": [{"id": "qwen3:8b"}, {"id": "gemma4"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append({"path": self.path, "body": body})
                if reject_schema and body["response_format"]["type"] == "json_schema":
                    self._send(400, {"error": "json_schema not supported"})
                    return
                content = json.dumps({"topics": ["Budget"]})
                if fenced:
                    content = f"```json\n{content}\n```"
                self._send(200, {"choices": [{"message": {"content": content}}]})

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/v1"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def server():
    s = FakeServer()
    yield s
    s.close()


def test_openai_provider_settings(clean_env):
    clean_env.setenv("LLM_PROVIDER", "OpenAI")
    clean_env.setenv("LLM_MODEL", "qwen3:8b")
    s = settings()
    assert s.llm_provider == "openai" and s.llm_model == "qwen3:8b"
    assert s.llm_url == "http://localhost:1234/v1"  # LM Studio default


def test_old_ollama_variables_still_work(clean_env):
    clean_env.setenv("OLLAMA_HOST", "http://gpu-box:11434/")
    clean_env.setenv("OLLAMA_MODEL", "gemma4")
    s = settings()
    assert (s.llm_provider, s.llm_url, s.llm_model) == ("ollama", "http://gpu-box:11434", "gemma4")
    clean_env.setenv("LLM_MODEL", "llama3.1")
    assert settings().llm_model == "llama3.1"  # the new name wins


def test_classifier_works_with_openai_compatible_server(clean_env, server):
    clean_env.setenv("LLM_PROVIDER", "openai")
    clean_env.setenv("LLM_URL", server.url)
    clean_env.setenv("LLM_MODEL", "qwen3:8b")
    assert isinstance(llm_client(), OpenAICompatibleClient)
    assert Classifier().topics("We talked about money.") == ["Budget"]
    sent = server.requests[-1]
    assert sent["path"] == "/v1/chat/completions"
    assert sent["body"]["model"] == "qwen3:8b" and sent["body"]["temperature"] == 0
    assert sent["body"]["response_format"]["type"] == "json_schema"
    assert sent["body"]["reasoning_effort"] == "none"


def test_fallback_to_json_mode_and_fences(clean_env):
    s = FakeServer(reject_schema=True, fenced=True)
    try:
        client = OpenAICompatibleClient(s.url)
        answer = client.chat(
            "m", [{"role": "user", "content": "Topics?"}], format={"type": "object"}, options={}
        )
        assert json.loads(answer.message.content) == {"topics": ["Budget"]}
        retry = s.requests[-1]["body"]
        assert retry["response_format"] == {"type": "json_object"}
        assert "reasoning_effort" not in retry
        assert "JSON schema" in retry["messages"][-1]["content"]
    finally:
        s.close()


def test_status_and_api_key(clean_env, server):
    clean_env.setenv("LLM_PROVIDER", "openai")
    clean_env.setenv("LLM_URL", server.url)
    clean_env.setenv("LLM_MODEL", "gemma4")
    clean_env.setenv("LLM_API_KEY", "local-secret")
    status = llm_status()
    assert status.reachable and status.model_available and status.provider == "openai"
    assert status.provider_label == "OpenAI-compatible server"
    assert server.requests[-1] == {"path": "/v1/models", "auth": "Bearer local-secret"}
    clean_env.setenv("LLM_MODEL", "mistral")
    assert not llm_status().model_available


@pytest.mark.parametrize("provider", ["openai", "ollama"])
def test_verify_tls_reaches_the_http_client(clean_env, provider):
    import ssl

    clean_env.setenv("LLM_PROVIDER", provider)
    clean_env.setenv("LLM_URL", "https://llm.internal/v1")

    def verify_mode():
        client = llm_client()
        http = client.http if provider == "openai" else client._client
        return http._transport._pool._ssl_context.verify_mode

    assert verify_mode() == ssl.CERT_REQUIRED  # default
    clean_env.setenv("LLM_VERIFY_TLS", "false")
    assert verify_mode() == ssl.CERT_NONE


@pytest.mark.parametrize(
    "url",
    [
        "https://api.openai.com/v1",
        "https://myres.openai.azure.com/openai",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "https://openrouter.ai/api/v1",
        "https://ollama.com",
        "https://bedrock-runtime.eu-central-1.amazonaws.com",
    ],
)
def test_public_cloud_is_refused(clean_env, url):
    with pytest.raises(ValueError, match="public cloud"):
        check_local(url)
    clean_env.setenv("LLM_PROVIDER", "openai")
    clean_env.setenv("LLM_URL", url)
    status = llm_status()
    assert not status.reachable and "public cloud" in status.error


def test_ollama_cloud_models_are_refused(clean_env):
    clean_env.setenv("LLM_MODEL", "gpt-oss:120b-cloud")
    with pytest.raises(ValueError, match="cloud model"):
        llm_client()


def test_local_addresses_are_allowed():
    for url in (
        "http://localhost:11434",
        "http://host.docker.internal:1234/v1",
        "http://10.0.0.5:8000/v1",
    ):
        check_local(url, "llama3.1")


def test_unknown_provider(clean_env):
    clean_env.setenv("LLM_PROVIDER", "copilot")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        llm_client()


def test_ollama_does_not_think_first(clean_env, monkeypatch):
    """Thinking would use up the room for the answer."""
    import ollama

    seen = {}
    monkeypatch.setattr(ollama.Client, "chat", lambda self, **kwargs: seen.update(kwargs))
    llm_client().chat(model="m", messages=[], format=None, options={})
    assert seen["think"] is False


def test_openai_answer_says_how_much_was_read(clean_env, server):
    answer = OpenAICompatibleClient(server.url).chat("m", [{"role": "user", "content": "x"}])
    assert (answer.done_reason, answer.prompt_eval_count) == (None, None)  # not told: no guess
