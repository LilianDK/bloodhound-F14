"""Document store: keeps the original file of every processed document in data/store, so it can
be opened again, and removes a document together with everything extracted from it."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from bloodhound_f14 import paths
from bloodhound_f14.documents import load_processed
from bloodhound_f14.items import (
    load_findings,
    load_items,
    load_meetings,
    save_findings,
    save_items,
    save_meetings,
)

MEDIA_TYPES = {".html": "text/html", ".htm": "text/html", ".txt": "text/plain"}


def safe_name(name: str) -> str:
    """The plain file name; rejects empty, hidden and path-like names."""
    clean = Path(name.replace("\\", "/")).name
    if not clean or clean.startswith(".") or clean != name.replace("\\", "/").split("/")[-1]:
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

    document: str
    original: bool  # the stored original was removed
    items: int  # results removed from the timeline
    meetings: int
    findings: int  # findings dropped because fewer than two of their results remain


def delete_document(name: str) -> Deletion:
    """Remove a document everywhere: original, input file, extracted text, processed list,
    its meeting, its results and findings that no longer connect two results."""
    name = safe_name(name)
    removed_original = False
    if (orig := original_path(name)) is not None:
        orig.unlink()
        removed_original = True
    for page in paths.list_confluence_pages(paths.CONFLUENCE_DIR):
        if page.name == name:
            rel = page.relative_to(paths.CONFLUENCE_DIR)
            page.unlink()
            for suffix in (".txt", ".json"):
                out = (paths.CONFLUENCE_OUTPUT_DIR / rel).with_suffix(suffix)
                if out.is_file():
                    out.unlink()

    docs = [d for d in load_processed(paths.PROCESSED_FILE) if d.name != name]
    if paths.PROCESSED_FILE.is_file():
        paths.PROCESSED_FILE.write_text(
            json.dumps([d.to_dict() for d in docs], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    items = load_items(paths.ITEMS_FILE)
    kept_items = [i for i in items if i.source != name]
    removed_ids = {i.id for i in items} - {i.id for i in kept_items}
    meetings = load_meetings(paths.MEETINGS_FILE)
    kept_meetings = [m for m in meetings if m.source != name]
    findings = load_findings(paths.FINDINGS_FILE)
    kept_findings = []
    for f in findings:
        ids = tuple(i for i in f.item_ids if i not in removed_ids)
        if len(ids) >= 2:
            kept_findings.append(
                f if ids == f.item_ids else type(f)(f.kind, f.topic, ids, f.explanation)
            )
    if len(kept_items) != len(items):
        save_items(kept_items, paths.ITEMS_FILE)
    if len(kept_meetings) != len(meetings):
        save_meetings(kept_meetings, paths.MEETINGS_FILE)
    if len(kept_findings) != len(findings) or kept_findings != findings:
        save_findings(kept_findings, paths.FINDINGS_FILE)
    return Deletion(
        document=name,
        original=removed_original,
        items=len(items) - len(kept_items),
        meetings=len(meetings) - len(kept_meetings),
        findings=len(findings) - len(kept_findings),
    )
