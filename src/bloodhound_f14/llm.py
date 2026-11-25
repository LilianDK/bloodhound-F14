"""Connection to the local LLM (Ollama): client factory and a status check for the UI/API."""

from __future__ import annotations

from dataclasses import dataclass

from bloodhound_f14.config import settings


def ollama_client(timeout: float | None = None):
    """An `ollama.Client` for the configured OLLAMA_HOST."""
    import ollama

    return ollama.Client(host=settings().ollama_host, timeout=timeout)


@dataclass(frozen=True)
class LLMStatus:
    """Result of `llm_status()`."""

    model: str  # configured model, e.g. "llama3.1"
    host: str  # Ollama URL
    reachable: bool  # Ollama answered
    model_available: bool  # the model is pulled and ready
    error: str = ""


def _same_model(configured: str, installed: str) -> bool:
    """ "llama3.1" matches "llama3.1:latest"; an explicit tag must match exactly."""
    if ":" in configured:
        return installed == configured
    return installed.split(":", 1)[0] == configured


def llm_status(client=None, timeout: float = 2.0) -> LLMStatus:
    """Ask Ollama which models it has. Never raises: problems end up in `error`."""
    cfg = settings()
    try:
        client = client or ollama_client(timeout=timeout)
        listed = client.list()
        # ollama>=0.4 returns objects, older versions plain dicts
        models = listed["models"] if isinstance(listed, dict) else listed.models
        names = [
            m.get("model") or m.get("name") if isinstance(m, dict) else m.model for m in models
        ]
        available = any(_same_model(cfg.ollama_model, n or "") for n in names)
        return LLMStatus(cfg.ollama_model, cfg.ollama_host, True, available)
    except Exception as exc:  # noqa: BLE001 - any connection problem means "not reachable"
        return LLMStatus(cfg.ollama_model, cfg.ollama_host, False, False, str(exc))
