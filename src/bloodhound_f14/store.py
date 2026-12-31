"""Document store: keeps the original file of every processed document in data/store, so it can
be opened again, and removes a document together with everything extracted from it."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from bloodhound_f14 import paths
from bloodhound_f14.documents import load_processed, save_processed
from bloodhound_f14.items import (
    Finding,
    load_findings,
    load_items,
    load_meetings,
    save_findings,
    save_items,
    save_meetings,
)
from bloodhound_f14.jsonstore import DATA_LOCK
from bloodhound_f14.projects import NO_PROJECT, assign_documents
from bloodhound_f14.transfers import drop_transfers

MEDIA_TYPES = {".html": "text/html", ".htm": "text/html", ".txt": "text/plain"}


def safe_name(name: str) -> str:
    """The plain file name; rejects empty, hidden and path-like names."""
    posix = name.replace("\\", "/")
    clean = Path(posix).name
    if not clean or clean.startswith(".") or clean != posix.split("/")[-1]:
        raise ValueError(f"Invalid document name: {name!r}")
    return clean


def store_original(name: str, content: bytes, directory: Path | None = None) -> Path:
    """Save (or replace) the original file of a document."""
    directory = directory or paths.STORE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / safe_name(name)
    target.write_bytes(content)
    return target


def original_path(name: str, directory: Path | None = None) -> Path | None:
    """Path of the stored original, or None if the store has no file for this document."""
    try:
        path = (directory or paths.STORE_DIR) / safe_name(name)
    except ValueError:
        return None
    return path if path.is_file() else None


def media_type(name: str) -> str:
    """Content type to serve a stored original with."""
    return MEDIA_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")


@dataclass(frozen=True)
class Deletion:
    """What `delete_document` removed."""

    document: str  # name of the document
    original: bool  # the stored original was removed
    items: int  # results removed from the timeline
    meetings: int  # number of meetings removed
    findings: int  # findings dropped because fewer than two of their results remain


def delete_document(name: str) -> Deletion:
    """Remove a document everywhere: original, input file, extracted text, processed list,
    its meeting, its results, its place in a project and findings that no longer connect two results."""
    name = safe_name(name)
    with DATA_LOCK:
        return _delete_document(name)


def _delete_document(name: str) -> Deletion:
    original = _delete_original(name)
    _delete_pages(name)
    if paths.PROCESSED_FILE.is_file():
        save_processed(d for d in load_processed() if d.name != name)

    items, meetings, findings = load_items(), load_meetings(), load_findings()
    kept_items = [i for i in items if i.source != name]
    kept_meetings = [m for m in meetings if m.source != name]
    kept_findings = without_items(findings, {i.id for i in items} - {i.id for i in kept_items})
    if kept_items != items:
        save_items(kept_items)
    if kept_meetings != meetings:
        save_meetings(kept_meetings)
    if kept_findings != findings:
        save_findings(kept_findings)
    drop_transfers(name)
    assign_documents([name], NO_PROJECT)
    return Deletion(
        document=name,
        original=original,
        items=len(items) - len(kept_items),
        meetings=len(meetings) - len(kept_meetings),
        findings=len(findings) - len(kept_findings),
    )


def _delete_original(name: str) -> bool:
    """Remove the stored original; False if there was none."""
    path = original_path(name)
    if path is None:
        return False
    path.unlink()
    return True


def _delete_pages(name: str) -> None:
    """Remove the input files with this name and what was written to output/ for them."""
    for page in paths.list_confluence_pages(paths.CONFLUENCE_DIR):
        if page.name == name:
            page.unlink()
            for suffix in (".txt", ".json"):
                paths.output_file(page, suffix).unlink(missing_ok=True)


def without_items(findings: list[Finding], removed_ids: set[str]) -> list[Finding]:
    """Findings without the removed results; those left with fewer than two are dropped."""
    kept = [
        replace(f, item_ids=tuple(i for i in f.item_ids if i not in removed_ids)) for f in findings
    ]
    return [f for f in kept if len(f.item_ids) >= 2]
