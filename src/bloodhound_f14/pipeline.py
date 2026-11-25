"""The processing pipeline, independent of FastAPI and Streamlit.

For every document:
    1. keep the original in the document store            (store.py)
    2. extract the text                                    (extract.py, built-in or a service)
       -> output/confluence/<name>.txt
    3. classify with Ollama: topics, meeting yes/no, results, S/C/S summary   (classify.py)
       -> output/confluence/<name>.json, data/items.json, data/meetings.json
    4. add it to the processed-documents list              (documents.py)
Afterwards, once per batch:
    5. analyze all results again: conflicts, repeats, relations   -> data/findings.json
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from bloodhound_f14 import paths
from bloodhound_f14.classify import Classifier
from bloodhound_f14.documents import record_processed
from bloodhound_f14.extract import Extractor, get_extractor
from bloodhound_f14.items import (
    Finding,
    Meeting,
    all_topics,
    load_items,
    load_meetings,
    save_findings,
    save_items,
    save_meetings,
)
from bloodhound_f14.store import safe_name, store_original

SUPPORTED_SUFFIXES = (".html", ".htm")


@dataclass
class BatchOutcome:
    """What `process_pages` did."""

    processed: list[str]  # paths relative to input/confluence
    output_dir: str
    findings: list[Finding] = field(default_factory=list)


def save_input(name: str, content: bytes) -> Path:
    """Put a new document into input/confluence (and the store), ready to be processed.
    Raises ValueError for unsafe names and unsupported file types."""
    name = safe_name(name)
    if not name.lower().endswith(SUPPORTED_SUFFIXES):
        raise ValueError(f"{name}: only {', '.join(SUPPORTED_SUFFIXES)} is supported")
    paths.CONFLUENCE_DIR.mkdir(parents=True, exist_ok=True)
    page = paths.CONFLUENCE_DIR / name
    page.write_bytes(content)
    store_original(name, content)
    return page


def process_pages(
    pages: list[Path],
    classifier: Classifier | None,
    extractor: Extractor | None = None,
) -> BatchOutcome:
    """Run the pipeline for `pages` (files below input/confluence). Without a classifier the
    text is only extracted (no Ollama). Results of a document processed before are replaced."""
    extractor = extractor or get_extractor()
    all_items = load_items(paths.ITEMS_FILE)
    meetings = load_meetings(paths.MEETINGS_FILE)
    src, out = paths.CONFLUENCE_DIR, paths.CONFLUENCE_OUTPUT_DIR
    processed = []
    for page in pages:
        rel = page.relative_to(src)
        store_original(page.name, page.read_bytes())
        extracted = extractor(page)
        target = (out / rel).with_suffix(".txt")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"{extracted.title}\n\n{extracted.text}\n", encoding="utf-8")

        doc_type, summary = "confluence", {}
        if classifier is not None:
            modified = datetime.fromtimestamp(page.stat().st_mtime).date()
            c = classifier.classify(
                extracted.text,
                source=page.name,
                fallback_date=modified,
                known_topics=all_topics(all_items),
            )
            meta = {"name": extracted.name, "title": extracted.title, **c.to_json()}
            target.with_suffix(".json").write_text(
                json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            # Replace earlier results from the same document, then add the new ones.
            all_items = [i for i in all_items if i.source != page.name] + c.items
            meetings = [m for m in meetings if m.source != page.name]
            if c.is_meeting_documentation:
                when = c.meeting_date or modified
                meetings.append(Meeting(page.name, extracted.title, when, tuple(c.topics)))
            doc_type = "meeting" if c.is_meeting_documentation else "other"
            summary = {
                "topics": c.topics,
                "situation": c.situation,
                "complication": c.complication,
                "solution": c.solution,
            }
        record_processed(page, doc_type, path=paths.PROCESSED_FILE, **summary)
        processed.append(rel.as_posix())

    outcome = BatchOutcome(processed=processed, output_dir=str(out))
    if classifier is not None:
        save_items(all_items, paths.ITEMS_FILE)
        save_meetings(meetings, paths.MEETINGS_FILE)
        outcome.findings = analyze_all(classifier)
    return outcome


def analyze_all(classifier: Classifier) -> list[Finding]:
    """Look for conflicts, repeats and relations across all stored results; save them."""
    findings = classifier.analyze(load_items(paths.ITEMS_FILE), load_meetings(paths.MEETINGS_FILE))
    save_findings(findings, paths.FINDINGS_FILE)
    return findings
