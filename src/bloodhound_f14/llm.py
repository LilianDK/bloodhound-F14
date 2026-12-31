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
from functools import partial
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


def _auth_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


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

        self.base_url = base_url.rstrip("/")
        self.http = httpx.Client(headers=_auth_headers(api_key), timeout=timeout, verify=verify)

    def chat(
        self, model: str, messages: list[dict[str, str]], *, format: Any = None, options: Any = None
    ):
        """Like `ollama.Client.chat`: `format` is a JSON schema, the answer is in
        `response.message.content`. The size of the context is set on the server, this API has
        no option for it."""
        # Models that think first would use up the room for the answer.
        body: dict[str, Any] = {"model": model, "messages": messages, "reasoning_effort": "none"}
        if options and "temperature" in options:
            body["temperature"] = options["temperature"]
        if format is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": format},
            }
        url = f"{self.base_url}/chat/completions"
        response = self.http.post(url, json=body)
        if response.status_code in (400, 422):  # some servers do not know this field
            del body["reasoning_effort"]
            response = self.http.post(url, json=body)
        if response.status_code in (400, 422) and format is not None:
            # Some servers do not support JSON schemas: fall back to plain JSON mode and put
            # the schema into the prompt.
            hint = "\n\nAnswer only with JSON that follows this JSON schema:\n" + json.dumps(format)
            body["messages"] = messages[:-1] + [
                {**messages[-1], "content": messages[-1]["content"] + hint}
            ]
            body["response_format"] = {"type": "json_object"}
            response = self.http.post(url, json=body)
        response.raise_for_status()
        answer = response.json()
        choice = answer["choices"][0]
        return SimpleNamespace(
            message=SimpleNamespace(content=_strip_fences(choice["message"]["content"] or "")),
            done_reason=choice.get("finish_reason"),
            prompt_eval_count=(answer.get("usage") or {}).get("prompt_tokens"),
        )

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

    client = ollama.Client(
        host=cfg.llm_url,
        timeout=timeout,
        headers=_auth_headers(cfg.llm_api_key),
        verify=cfg.llm_verify_tls,
    )
    # Models that think first would use up the room for the answer.
    client.chat = partial(client.chat, think=False)
    return client


@dataclass(frozen=True)
class LLMStatus:
    """Result of `llm_status()`."""

    model: str  # configured model, e.g. "llama3.1"
    host: str  # URL of the local LLM server
    reachable: bool  # the server answered
    model_available: bool  # the model is installed/loaded and ready
    error: str = ""  # why the LLM cannot be used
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


def _model_names(listed: Any) -> list[str]:
    """Model names in the answer of `client.list()`: an object from ollama, or a plain dict from
    `OpenAICompatibleClient`."""
    if isinstance(listed, dict):
        return [m.get("model") or m.get("name") or "" for m in listed["models"]]
    return [m.model or "" for m in listed.models]


def llm_status(client=None, timeout: float = 2.0) -> LLMStatus:
    """Ask the LLM server which models it has. Never raises: problems end up in `error`."""
    cfg = settings()
    base = {"model": cfg.llm_model, "host": cfg.llm_url, "provider": cfg.llm_provider}
    try:
        client = client or llm_client(timeout=timeout)
        available = any(_same_model(cfg.llm_model, n) for n in _model_names(client.list()))
        return LLMStatus(**base, reachable=True, model_available=available)
    except Exception as exc:  # noqa: BLE001 - any connection problem means "not reachable"
        return LLMStatus(**base, reachable=False, model_available=False, error=str(exc))
