"""All runtime settings in one place, read from environment variables.

Every setting has a sensible default for running locally. In Docker they are set in
docker-compose.yml, which in turn reads an optional `.env` file next to it (see .env.example).

| Variable                     | Default                    | Used by  | Meaning                         |
|------------------------------|----------------------------|----------|---------------------------------|
| BLOODHOUND_ROOT              | current directory          | all      | project folder (input/, data/…) |
| LLM_PROVIDER                 | ollama                     | API, UI  | `ollama` or `openai` (any local OpenAI-compatible server) |
| LLM_URL (or OLLAMA_HOST)     | see below                  | API, UI  | where the local LLM server runs |
| LLM_MODEL (or OLLAMA_MODEL)  | llama3.1                   | API, UI  | model used for every LLM step   |
| LLM_API_KEY                  | (empty)                    | API, UI  | only if the local server wants a key |
| LLM_VERIFY_TLS               | true                       | API, UI  | false = accept any certificate of the LLM server |
| LLM_CONTEXT                  | 8192                       | API      | tokens the model reads at once  |
| RESULT_LANGUAGE              | (empty = like the document)| API      | e.g. `German` or `English`      |
| SSL_CERT_FILE                | (empty)                    | API, UI  | PEM file with the CA certificates to trust (read by httpx) |
| BLOODHOUND_EXTRACTOR_URL     | (empty = built-in)         | API      | external text extractor service |
| DOCSI_URL                    | (empty = off)              | API      | docsi server that receives results |
| DOCSI_API_KEY                | (empty)                    | API      | key created by a docsi administrator |
| BLOODHOUND_API_URL           | http://localhost:8000      | UI       | how the UI server reaches the API |
| BLOODHOUND_API_PUBLIC_URL    | = BLOODHOUND_API_URL       | UI       | how the browser reaches the API |

LLM_URL defaults to http://localhost:11434 for Ollama and http://localhost:1234/v1 (LM Studio)
for `openai`. Other OpenAI-compatible servers: llama.cpp `llama-server` (…:8080/v1), vLLM
(…:8000/v1), LocalAI, Jan. Public cloud endpoints are refused (see bloodhound_f14.llm).

Settings are read when `settings()` is called (not at import), so tests and long-running
processes pick up changes to the environment.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Snapshot of the configuration (see the table in the module docstring)."""

    llm_provider: str  # "ollama" or "openai"
    llm_url: str  # address of the local LLM server
    llm_model: str  # model used for every step
    llm_api_key: str  # key for the LLM server, "" means: none
    llm_verify_tls: bool  # check the certificate of the LLM server
    llm_context: int  # tokens
    result_language: str  # "" means: the language of the document
    extractor_url: str  # "" means: use the built-in HTML extractor (bloodhound_f14.extract)
    docsi_url: str  # "" means: sending results to docsi is off
    docsi_api_key: str  # key created by a docsi administrator
    api_url: str  # how the UI server reaches the API
    public_api_url: str  # how the browser reaches the API


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


DEFAULT_LLM_URLS = {"ollama": "http://localhost:11434", "openai": "http://localhost:1234/v1"}


def settings() -> Settings:
    """Current settings from the environment."""
    provider = _env("LLM_PROVIDER", "ollama").lower()
    api_url = _env("BLOODHOUND_API_URL", "http://localhost:8000").rstrip("/")
    return Settings(
        llm_provider=provider,
        llm_url=_env("LLM_URL", _env("OLLAMA_HOST", DEFAULT_LLM_URLS.get(provider, ""))).rstrip(
            "/"
        ),
        llm_model=_env("LLM_MODEL", _env("OLLAMA_MODEL", "llama3.1")),
        llm_api_key=_env("LLM_API_KEY", ""),
        llm_verify_tls=_env("LLM_VERIFY_TLS", "true").lower() not in ("0", "false", "no", "off"),
        llm_context=max(4096, int(_env("LLM_CONTEXT", "8192"))),
        result_language=_env("RESULT_LANGUAGE", ""),
        extractor_url=_env("BLOODHOUND_EXTRACTOR_URL", "").rstrip("/"),
        docsi_url=_env("DOCSI_URL", "").rstrip("/"),
        docsi_api_key=_env("DOCSI_API_KEY", ""),
        api_url=api_url,
        public_api_url=_env("BLOODHOUND_API_PUBLIC_URL", api_url).rstrip("/"),
    )
