"""Lists of records as JSON files: the storage format of everything under data/."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol, TypeVar

T = TypeVar("T")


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
    path.write_text(
        json.dumps([r.to_dict() for r in records], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
