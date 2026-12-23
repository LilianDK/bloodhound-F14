"""The processing pipeline, independent of FastAPI and Streamlit.

For every document:
    1. keep the original in the document store            (store.py)
    2. extract the text                                    (extract.py, built-in or a service)
       -> output/confluence/<name>.txt
    3. classify with the LLM: topics, meeting yes/no, results, S/C/S summary   (classify.py)
       -> output/confluence/<name>.json, data/items.json, data/meetings.json
    4. add it to the processed-documents list              (documents.py)
Afterwards, once per batch:
    5. analyze all results again: conflicts, repeats, relations   -> data/findings.json
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from bloodhound_f14 import paths
from bloodhound_f14.classify import Classification, Classifier
from bloodhound_f14.documents import SCS_PARTS, record_processed
from bloodhound_f14.extract import ExtractedText, Extractor, get_extractor
from bloodhound_f14.items import (
    Finding,
    Item,
    Meeting,
    all_topics,
    load_items,
    load_meetings,
    save_findings,
    save_items,
    save_meetings,
)
from bloodhound_f14.store import safe_name, store_original


class UnsupportedFileType(ValueError):
    """The document has a file type the pipeline cannot read."""


@dataclass
class BatchOutcome:
    """What `process_pages` did."""

    processed: list[str]  # paths relative to input/confluence
    output_dir: str
    findings: list[Finding] = field(default_factory=list)


def save_input(name: str, content: bytes) -> Path:
    """Put a new document into input/confluence (and the store), ready to be processed.
    Raises ValueError for unsafe names and UnsupportedFileType for other file types."""
    name = safe_name(name)
    if not name.lower().endswith(paths.HTML_SUFFIXES):
        raise UnsupportedFileType(f"{name}: only {', '.join(paths.HTML_SUFFIXES)} is supported")
    paths.CONFLUENCE_DIR.mkdir(parents=True, exist_ok=True)
    page = paths.CONFLUENCE_DIR / name
    page.write_bytes(content)
    store_original(name, content)
    return page


@dataclass
class _Results:
    """All stored results while a batch runs; written back once at the end."""

    items: list[Item]
    meetings: list[Meeting]

    @classmethod
    def load(cls) -> _Results:
        return cls(load_items(), load_meetings())

    def save(self) -> None:
        save_items(self.items)
        save_meetings(self.meetings)

    def replace(self, source: str, title: str, c: Classification, fallback_date: date) -> None:
        """Swap earlier results of the document `source` for the new ones."""
        self.items = [i for i in self.items if i.source != source] + c.items
        self.meetings = [m for m in self.meetings if m.source != source]
        if c.is_meeting_documentation:
            when = c.meeting_date or fallback_date
            self.meetings.append(Meeting(source, title, when, tuple(c.topics)))


def process_pages(
    pages: list[Path],
    classifier: Classifier | None,
    extractor: Extractor | None = None,
) -> BatchOutcome:
    """Run the pipeline for `pages` (files below input/confluence). Without a classifier the
    text is only extracted (no LLM). Results of a document processed before are replaced."""
    extractor = extractor or get_extractor()
    results = _Results.load()
    outcome = BatchOutcome(processed=[], output_dir=str(paths.CONFLUENCE_OUTPUT_DIR))
    for page in pages:
        store_original(page.name, page.read_bytes())
        extracted = extractor(page)
        text_file = _write_text(page, extracted)
        if classifier is None:
            record_processed(page, "confluence")
        else:
            c = _classify_page(page, extracted, classifier, results)
            _write_answer(text_file.with_suffix(".json"), extracted, c)
            record_processed(
                page,
                "meeting" if c.is_meeting_documentation else "other",
                topics=c.topics,
                **{part: getattr(c, part) for part in SCS_PARTS},
            )
        outcome.processed.append(page.relative_to(paths.CONFLUENCE_DIR).as_posix())

    if classifier is not None:
        results.save()
        outcome.findings = analyze_all(classifier)
    return outcome


def _write_text(page: Path, extracted: ExtractedText) -> Path:
    """Write the extracted text to output/confluence, in the same subfolder as the input."""
    target = paths.output_file(page, ".txt")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"{extracted.title}\n\n{extracted.text}\n", encoding="utf-8")
    return target


def _classify_page(
    page: Path, extracted: ExtractedText, classifier: Classifier, results: _Results
) -> Classification:
    """Run the LLM steps for one page and put what it found into `results`."""
    modified = datetime.fromtimestamp(page.stat().st_mtime).date()
    c = classifier.classify(
        extracted.text,
        source=page.name,
        fallback_date=modified,
        known_topics=all_topics(results.items),
    )
    results.replace(page.name, extracted.title, c, modified)
    return c


def _write_answer(target: Path, extracted: ExtractedText, c: Classification) -> None:
    meta = {"name": extracted.name, "title": extracted.title, **c.to_json()}
    target.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def analyze_all(classifier: Classifier) -> list[Finding]:
    """Look for conflicts, repeats and relations across all stored results; save them."""
    findings = classifier.analyze(load_items(), load_meetings())
    save_findings(findings)
    return findings
