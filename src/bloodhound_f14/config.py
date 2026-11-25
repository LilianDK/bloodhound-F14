"""All runtime settings in one place, read from environment variables.

Every setting has a sensible default for running locally. In Docker they are set in
docker-compose.yml, which in turn reads an optional `.env` file next to it (see .env.example).

| Variable                     | Default                    | Used by  | Meaning                         |
|------------------------------|----------------------------|----------|---------------------------------|
| BLOODHOUND_ROOT              | current directory          | all      | project folder (input/, data/…) |
| OLLAMA_HOST                  | http://localhost:11434     | API, UI  | where Ollama runs               |
| OLLAMA_MODEL                 | llama3.1                   | API, UI  | model used for every LLM step   |
| BLOODHOUND_EXTRACTOR_URL     | (empty = built-in)         | API      | external text extractor service |
| BLOODHOUND_API_URL           | http://localhost:8000      | UI       | how the UI server reaches the API |
| BLOODHOUND_API_PUBLIC_URL    | = BLOODHOUND_API_URL       | UI       | how the browser reaches the API |

Settings are read when `settings()` is called (not at import), so tests and long-running
processes pick up changes to the environment.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Snapshot of the configuration (see the table in the module docstring)."""

    ollama_host: str
    ollama_model: str
    extractor_url: str  # "" means: use the built-in HTML extractor (bloodhound_f14.extract)
    api_url: str
    public_api_url: str


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


def settings() -> Settings:
    """Current settings from the environment."""
    api_url = _env("BLOODHOUND_API_URL", "http://localhost:8000").rstrip("/")
    return Settings(
        ollama_host=_env("OLLAMA_HOST", "http://localhost:11434").rstrip("/"),
        ollama_model=_env("OLLAMA_MODEL", "llama3.1"),
        extractor_url=_env("BLOODHOUND_EXTRACTOR_URL", "").rstrip("/"),
        api_url=api_url,
        public_api_url=_env("BLOODHOUND_API_PUBLIC_URL", api_url).rstrip("/"),
    )
