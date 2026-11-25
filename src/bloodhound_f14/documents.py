"""Registry of processed documents, stored as JSON in data/processed.json."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from bloodhound_f14.paths import PROCESSED_FILE


@dataclass(frozen=True)
class ProcessedDocument:
    """One entry in the processed-documents list (Documents view)."""

    name: str
    date: datetime
    type: str
    topics: tuple[str, ...] = ()  # AI-generated topics (clustering)
    # Situation - Complication - Solution summary, a few bullet points each (may be empty)
    situation: tuple[str, ...] = ()
    complication: tuple[str, ...] = ()
    solution: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        d = asdict(self)
        d["date"] = self.date.isoformat(timespec="seconds")
        for key in ("topics", "situation", "complication", "solution"):
            d[key] = list(d[key])
        return d

    @classmethod
    def from_dict(cls, d: dict) -> ProcessedDocument:
        return cls(
            name=d["name"],
            date=datetime.fromisoformat(d["date"]),
            type=d["type"],
            topics=tuple(d.get("topics", ())),
            situation=tuple(d.get("situation", ())),
            complication=tuple(d.get("complication", ())),
            solution=tuple(d.get("solution", ())),
        )


def load_processed(path: Path = PROCESSED_FILE) -> list[ProcessedDocument]:
    """All processed documents, newest first."""
    if not path.is_file():
        return []
    items = json.loads(path.read_text(encoding="utf-8"))
    docs = [ProcessedDocument.from_dict(i) for i in items]
    return sorted(docs, key=lambda d: d.date, reverse=True)


def record_processed(
    document: Path | str,
    doc_type: str | None = None,
    date: datetime | None = None,
    path: Path = PROCESSED_FILE,
    topics: list[str] | tuple[str, ...] = (),
    situation: list[str] | tuple[str, ...] = (),
    complication: list[str] | tuple[str, ...] = (),
    solution: list[str] | tuple[str, ...] = (),
) -> ProcessedDocument:
    """Add a document to the registry, replacing an earlier entry with the same name.
    Type defaults to the file extension (e.g. "pdf")."""
    p = Path(document)
    doc = ProcessedDocument(
        name=p.name,
        date=date or datetime.now().replace(microsecond=0),
        type=doc_type or (p.suffix.lstrip(".").lower() or "unknown"),
        topics=tuple(topics),
        situation=tuple(situation),
        complication=tuple(complication),
        solution=tuple(solution),
    )
    existing = [d for d in load_processed(path) if d.name != doc.name]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([d.to_dict() for d in [*existing, doc]], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return doc
