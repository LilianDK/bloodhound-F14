"""Connection to the local LLM: client factory and a status check for the UI/API.

Two kinds of local servers can be connected (LLM_PROVIDER, see bloodhound_f14.config):

- `ollama`: Ollama, talked to with the `ollama` package.
- `openai`: any local server with an OpenAI-compatible API (`/v1/chat/completions` and
  `/v1/models`), for example LM Studio, llama.cpp `llama-server`, vLLM, LocalAI or Jan.

Both clients offer the same two methods, `chat(...)` and `list()`, so the classifier does not
care which one it gets.

bloodhound never talks to a public cloud LLM: known cloud API hosts and Ollama cloud models
are refused with a `ValueError` before any request is sent.

An LLM server with a certificate from an internal CA: point SSL_CERT_FILE to a PEM file with that
CA (httpx reads it). LLM_VERIFY_TLS=false turns the check off instead.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlparse

from bloodhound_f14.config import settings

PROVIDERS = {"ollama": "Ollama", "openai": "OpenAI-compatible server"}

# Hosts (and their subdomains) of public cloud LLM APIs. Requests to them are refused.
PUBLIC_CLOUD_HOSTS = (
    "openai.com",
    "openai.azure.com",
    "cognitiveservices.azure.com",
    "models.inference.ai.azure.com",
    "anthropic.com",
    "googleapis.com",
    "mistral.ai",
    "groq.com",
    "together.xyz",
    "together.ai",
    "openrouter.ai",
    "deepseek.com",
    "cohere.com",
    "cohere.ai",
    "x.ai",
    "perplexity.ai",
    "fireworks.ai",
    "deepinfra.com",
    "huggingface.co",
    "amazonaws.com",
    "ollama.com",
)


def check_local(url: str, model: str = "") -> None:
    """Raise `ValueError` if `url` points to a public cloud LLM API or `model` is an Ollama
    cloud model (those run on ollama.com, not on this machine)."""
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    for cloud in PUBLIC_CLOUD_HOSTS:
        if host == cloud or host.endswith("." + cloud):
            raise ValueError(
                f"{host} is a public cloud LLM service. bloodhound only connects to a local LLM."
            )
    if model.endswith(("-cloud", ":cloud")):
        raise ValueError(
            f"{model} is an Ollama cloud model that runs on ollama.com. Use a local model."
        )


class OpenAICompatibleClient:
    """Minimal client for a local OpenAI-compatible server, shaped like `ollama.Client`."""

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        timeout: float | None = None,
        verify: bool = True,
    ) -> None:
        import httpx

        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.base_url = base_url.rstrip("/")
        self.http = httpx.Client(headers=headers, timeout=timeout, verify=verify)

    def chat(
        self, model: str, messages: list[dict[str, str]], *, format: Any = None, options: Any = None
    ):
        """Like `ollama.Client.chat`: `format` is a JSON schema, the answer is in
        `response.message.content`."""
        body: dict[str, Any] = {"model": model, "messages": messages}
        if options and "temperature" in options:
            body["temperature"] = options["temperature"]
        if format is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": format},
            }
        response = self.http.post(f"{self.base_url}/chat/completions", json=body)
        if response.status_code in (400, 422) and format is not None:
            # Some servers do not support JSON schemas: fall back to plain JSON mode and put
            # the schema into the prompt.
            hint = "\n\nAnswer only with JSON that follows this JSON schema:\n" + json.dumps(format)
            body["messages"] = messages[:-1] + [
                {**messages[-1], "content": messages[-1]["content"] + hint}
            ]
            body["response_format"] = {"type": "json_object"}
            response = self.http.post(f"{self.base_url}/chat/completions", json=body)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"] or ""
        return SimpleNamespace(message=SimpleNamespace(content=_strip_fences(content)))

    def list(self) -> dict[str, list[dict[str, str]]]:
        """Like `ollama.Client.list`: the models the server offers."""
        response = self.http.get(f"{self.base_url}/models")
        response.raise_for_status()
        return {"models": [{"model": m.get("id", "")} for m in response.json().get("data", [])]}


def _strip_fences(text: str) -> str:
    """Remove a ```json ... ``` wrapper that some models put around their answer."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def llm_client(timeout: float | None = None):
    """A chat client for the configured local LLM (LLM_PROVIDER, LLM_URL, LLM_MODEL)."""
    cfg = settings()
    if cfg.llm_provider not in PROVIDERS:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{cfg.llm_provider}'. Use one of: {', '.join(PROVIDERS)}."
        )
    check_local(cfg.llm_url, cfg.llm_model)
    if cfg.llm_provider == "openai":
        return OpenAICompatibleClient(cfg.llm_url, cfg.llm_api_key, timeout, cfg.llm_verify_tls)
    import ollama

    headers = {"Authorization": f"Bearer {cfg.llm_api_key}"} if cfg.llm_api_key else None
    return ollama.Client(
        host=cfg.llm_url, timeout=timeout, headers=headers, verify=cfg.llm_verify_tls
    )


@dataclass(frozen=True)
class LLMStatus:
    """Result of `llm_status()`."""

    model: str  # configured model, e.g. "llama3.1"
    host: str  # URL of the local LLM server
    reachable: bool  # the server answered
    model_available: bool  # the model is installed/loaded and ready
    error: str = ""
    provider: str = "ollama"  # "ollama" or "openai"

    @property
    def provider_label(self) -> str:
        """Readable name of the server type, e.g. "Ollama"."""
        return PROVIDERS.get(self.provider, self.provider)


def _same_model(configured: str, installed: str) -> bool:
    """ "llama3.1" matches "llama3.1:latest"; an explicit tag must match exactly."""
    if ":" in configured:
        return installed == configured
    return installed.split(":", 1)[0] == configured


def llm_status(client=None, timeout: float = 2.0) -> LLMStatus:
    """Ask the LLM server which models it has. Never raises: problems end up in `error`."""
    cfg = settings()
    base = (cfg.llm_model, cfg.llm_url)
    try:
        client = client or llm_client(timeout=timeout)
        listed = client.list()
        # ollama>=0.4 returns objects, older versions plain dicts
        models = listed["models"] if isinstance(listed, dict) else listed.models
        names = [
            m.get("model") or m.get("name") if isinstance(m, dict) else m.model for m in models
        ]
        available = any(_same_model(cfg.llm_model, n or "") for n in names)
        return LLMStatus(*base, True, available, provider=cfg.llm_provider)
    except Exception as exc:  # noqa: BLE001 - any connection problem means "not reachable"
        return LLMStatus(*base, False, False, str(exc), provider=cfg.llm_provider)
