"""Opt-in, metadata-only Langfuse observations for LLM calls."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

logger = logging.getLogger(__name__)

REQUIRED_VARIABLES = ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")


def _enabled() -> bool:
    return all(os.getenv(key, "").strip() for key in REQUIRED_VARIABLES)


def _safely(action: str, call: Callable[[], Any]) -> Any:
    """Run a telemetry call. Problems are only logged: they must not break classification."""
    try:
        return call()
    except Exception:  # noqa: BLE001 - see docstring
        logger.warning("Could not %s Langfuse observation", action)
        return None


def _start(step: str, model: str) -> Any:
    from langfuse import get_client

    return get_client().start_observation(name=step, model=model, as_type="generation")


@contextmanager
def generation(step: str, model: str) -> Iterator[None]:
    """Record the enclosed LLM call (name, model, duration, error status) if tracing is on."""
    observation = _safely("start", lambda: _start(step, model)) if _enabled() else None
    try:
        yield
    except Exception:
        if observation is not None:
            _safely("update", lambda: observation.update(level="ERROR"))
        raise
    finally:
        if observation is not None:
            _safely("finish", lambda: observation.end())
