"""Registry of processed documents, stored as JSON in data/processed.json."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from bloodhound_f14 import paths
from bloodhound_f14.jsonstore import load_records, save_records

SCS_PARTS = ("situation", "complication", "solution")  # the summary of a document
_LIST_FIELDS = ("topics", *SCS_PARTS)


@dataclass(frozen=True)
class ProcessedDocument:
    """One entry in the processed-documents list (Documents view)."""

    name: str  # document name
    date: datetime  # when the document was processed
    type: str  # file type, e.g. "pdf"
    topics: tuple[str, ...] = ()  # AI-generated topics (clustering)
    # Situation - Complication - Solution summary, a few bullet points each (may be empty)
    situation: tuple[str, ...] = ()  # summary, bullet points on the situation
    complication: tuple[str, ...] = ()  # summary, bullet points on the complication
    solution: tuple[str, ...] = ()  # summary, bullet points on the solution
    unread: int = 0  # percent of the text the LLM could not read

    def to_dict(self) -> dict:
        lists = {key: list(getattr(self, key)) for key in _LIST_FIELDS}
        return {**asdict(self), "date": self.date.isoformat(timespec="seconds"), **lists}

    @classmethod
    def from_dict(cls, d: dict) -> ProcessedDocument:
        lists = {key: tuple(d.get(key, ())) for key in _LIST_FIELDS}
        return cls(
            d["name"],
            datetime.fromisoformat(d["date"]),
            d["type"],
            unread=d.get("unread", 0),
            **lists,
        )


def load_processed(path: Path | None = None) -> list[ProcessedDocument]:
    """All processed documents, newest first."""
    docs = load_records(path or paths.PROCESSED_FILE, ProcessedDocument.from_dict)
    return sorted(docs, key=lambda d: d.date, reverse=True)


def save_processed(docs: Iterable[ProcessedDocument], path: Path | None = None) -> None:
    """Write the whole list to data/processed.json."""
    save_records(docs, path or paths.PROCESSED_FILE)


def record_processed(
    document: Path | str,
    doc_type: str | None = None,
    date: datetime | None = None,
    path: Path | None = None,
    topics: Iterable[str] = (),
    situation: Iterable[str] = (),
    complication: Iterable[str] = (),
    solution: Iterable[str] = (),
    unread: int = 0,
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
        unread=unread,
    )
    others = [d for d in load_processed(path) if d.name != doc.name]
    save_processed([*others, doc], path)
    return doc
