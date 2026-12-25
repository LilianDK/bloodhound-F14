"""Lists of records as JSON files: the storage format of everything under data/.

Only the API process changes these files after the start. Whoever changes one holds `DATA_LOCK`
from loading the current content until it is saved, so that no change gets lost. Never hold it
during an LLM or network call.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol, TypeVar

T = TypeVar("T")

DATA_LOCK = threading.RLock()


class Record(Protocol):
    """Anything that can be written with `save_records`."""

    def to_dict(self) -> dict: ...


def load_records(path: Path, from_dict: Callable[[dict], T]) -> list[T]:
    """All records of a file; an empty list if the file does not exist yet."""
    if not path.is_file():
        return []
    return [from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]


def save_records(records: Iterable[Record], path: Path) -> None:
    """Replace the content of a file with `records` (folders are created if needed)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps([r.to_dict() for r in records], indent=2, ensure_ascii=False)
    # Swap in the finished file, so that the UI never reads a half-written one.
    finished = path.with_name(f".{path.name}.tmp")
    finished.write_text(text, encoding="utf-8")
    try:
        os.replace(finished, path)
    except PermissionError:  # Windows: someone is reading the file right now
        path.write_text(text, encoding="utf-8")
        finished.unlink(missing_ok=True)
