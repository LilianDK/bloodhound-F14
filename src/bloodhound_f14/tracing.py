"""Opt-in, metadata-only Langfuse observations for Ollama calls."""

import logging
import os
from contextlib import contextmanager

logger = logging.getLogger(__name__)


@contextmanager
def generation(step: str, model: str):
    observation = None
    if all(
        os.getenv(key, "").strip()
        for key in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
    ):
        try:
            from langfuse import get_client

            observation = get_client().start_observation(
                name=step, model=model, as_type="generation"
            )
        except Exception:  # noqa: BLE001 - telemetry must not break classification
            logger.warning("Could not start Langfuse observation")

    try:
        yield
    except Exception:
        if observation is not None:
            try:
                observation.update(level="ERROR")
            except Exception:  # noqa: BLE001 - telemetry must not break classification
                logger.warning("Could not update Langfuse observation")
        raise
    finally:
        if observation is not None:
            try:
                observation.end()
            except Exception:  # noqa: BLE001 - telemetry must not break classification
                logger.warning("Could not finish Langfuse observation")
