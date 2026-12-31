"""The processing pipeline, independent of FastAPI and Streamlit.

For every document:
    1. keep the original in the document store            (store.py)
    2. extract the text                                    (extract.py, built-in or a service)
       -> output/confluence/<name>.txt
    3. classify with the LLM: topics, meeting yes/no, results, S/C/S summary   (classify.py)
       -> output/confluence/<name>.json, data/items.json, data/meetings.json
    4. add it to the processed-documents list              (documents.py)
Results are saved after every document. A document that is deleted or replaced while it is being
processed is left out, so an analysis never brings back what was removed in the meantime.
Afterwards, once per batch and project:
    5. analyze its results again: conflicts, repeats, relations   -> data/findings.json
Results of different projects are never compared (projects.py).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from bloodhound_f14 import paths, translations
from bloodhound_f14.classify import Classification, Classifier
from bloodhound_f14.documents import SCS_PARTS, load_processed, record_processed
from bloodhound_f14.extract import ExtractedText, Extractor, get_extractor
from bloodhound_f14.items import (
    Finding,
    Meeting,
    all_topics,
    load_findings,
    load_items,
    load_meetings,
    save_findings,
    save_items,
    save_meetings,
)
from bloodhound_f14.jsonstore import DATA_LOCK
from bloodhound_f14.projects import (
    NO_PROJECT,
    NO_PROJECT_NAME,
    assign_documents,
    document_projects,
    project_of,
    separate_findings,
)
from bloodhound_f14.store import original_path, safe_name, store_original
from bloodhound_f14.transfers import drop_transfers

_ANALYSIS_LOCK = threading.Lock()  # one analysis at a time; the last one sees all results


class UnsupportedFileType(ValueError):
    """The document has a file type the pipeline cannot read."""


class DocumentExists(ValueError):
    """A document with this name already belongs to another project."""


@dataclass
class BatchOutcome:
    """What `process_pages` did."""

    processed: list[str]  # paths relative to input/confluence
    output_dir: str  # folder with the extracted texts and answers
    findings: list[Finding] = field(default_factory=list)  # conflicts, repeats and relations found


def check_input(name: str, project_id: str | None = None) -> str:
    """The safe name of a new document. Raises ValueError for unsafe names, UnsupportedFileType
    for other file types and DocumentExists if it would replace one of another project."""
    name = safe_name(name)
    if not name.lower().endswith(paths.HTML_SUFFIXES):
        raise UnsupportedFileType(f"{name}: only {', '.join(paths.HTML_SUFFIXES)} is supported")
    if project_id is not None:
        owner = project_of(name)
        known = (
            owner or original_path(name) is not None or name in {d.name for d in load_processed()}
        )
        if known and (owner.id if owner else NO_PROJECT) != project_id:
            place = owner.name if owner else NO_PROJECT_NAME
            raise DocumentExists(
                f"{name} already exists in {place}. Move it to the project or rename the file."
            )
    return name


def save_input(name: str, content: bytes, project_id: str | None = None) -> Path:
    """Put a new document into input/confluence (and the store), ready to be processed.
    `project_id` None: a known document stays in its project. Raises like `check_input`."""
    paths.CONFLUENCE_DIR.mkdir(parents=True, exist_ok=True)
    with DATA_LOCK:
        name = check_input(name, project_id)
        if project_id is not None:
            assign_documents([name], project_id)
        page = paths.CONFLUENCE_DIR / name
        page.write_bytes(content)
        store_original(name, content)
        translations.accept(name, content)
    return page


def _content(page: Path) -> bytes | None:
    """The file's content, or None if it was deleted."""
    try:
        return page.read_bytes()
    except FileNotFoundError:
        return None


def _save_results(source: str, title: str, c: Classification, fallback_date: date) -> None:
    """Swap the stored results of the document `source` for the new ones."""
    save_items([i for i in load_items() if i.source != source] + c.items)
    meetings = [m for m in load_meetings() if m.source != source]
    if c.is_meeting_documentation:
        when = c.meeting_date or fallback_date
        meetings.append(Meeting(source, title, when, tuple(c.topics)))
    save_meetings(meetings)
    drop_transfers(source, keep={i.id for i in c.items})


def process_pages(
    pages: list[Path],
    classifier: Classifier | None,
    extractor: Extractor | None = None,
) -> BatchOutcome:
    """Run the pipeline for `pages` (files below input/confluence). Without a classifier the
    text is only extracted (no LLM). Results of a document processed before are replaced."""
    extractor = extractor or get_extractor()
    outcome = BatchOutcome(processed=[], output_dir=str(paths.CONFLUENCE_OUTPUT_DIR))
    for page in pages:
        if _process_page(page, classifier, extractor):
            outcome.processed.append(page.relative_to(paths.CONFLUENCE_DIR).as_posix())
    if classifier is not None:
        owner = document_projects()
        touched = {owner.get(Path(name).name, NO_PROJECT) for name in outcome.processed}
        outcome.findings = analyze_all(classifier, touched)
    return outcome


def _process_page(page: Path, classifier: Classifier | None, extractor: Extractor) -> bool:
    """Run steps 1-4 for one page. False if it was deleted or replaced in the meantime."""
    with DATA_LOCK:
        content = _content(page)
        if content is None:
            return False
        store_original(page.name, content)
        modified = datetime.fromtimestamp(page.stat().st_mtime).date()
    try:
        extracted = extractor(page)
    except FileNotFoundError:
        return False
    c = None
    if classifier is not None:
        c = classifier.classify(
            extracted.text,
            source=page.name,
            fallback_date=modified,
            known_topics=_topics_of_project(page.name),
        )

    with DATA_LOCK:
        if _content(page) != content:
            return False
        text_file = _write_text(page, extracted)
        if c is None:
            record_processed(page, "confluence")
            return True
        _write_answer(text_file.with_suffix(".json"), extracted, c)
        _save_results(page.name, extracted.title, c, modified)
        record_processed(
            page,
            "meeting" if c.is_meeting_documentation else "other",
            topics=c.topics,
            unread=c.unread,
            **{part: getattr(c, part) for part in SCS_PARTS},
        )
    return True


def _write_text(page: Path, extracted: ExtractedText) -> Path:
    """Write the extracted text to output/confluence, in the same subfolder as the input."""
    target = paths.output_file(page, ".txt")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"{extracted.title}\n\n{extracted.text}\n", encoding="utf-8")
    return target


def _write_answer(target: Path, extracted: ExtractedText, c: Classification) -> None:
    meta = {"name": extracted.name, "title": extracted.title, **c.to_json()}
    target.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def _topics_of_project(document: str) -> list[str]:
    """Topics already used in the project of a document."""
    with DATA_LOCK:
        owner, items = document_projects(), load_items()
    project_id = owner.get(document, NO_PROJECT)
    return all_topics([i for i in items if owner.get(i.source, NO_PROJECT) == project_id])


def analyze_all(
    classifier: Classifier, project_ids: Collection[str] | None = None
) -> list[Finding]:
    """Look for conflicts, repeats and relations within each project; save and return them.
    With `project_ids` only these projects are analyzed, the findings of the others stay."""
    with _ANALYSIS_LOCK:
        with DATA_LOCK:
            items, meetings, owner = load_items(), load_meetings(), document_projects()
        present = {owner.get(i.source, NO_PROJECT) for i in items}
        chosen = present if project_ids is None else present & set(project_ids)
        analyzed: set[str] = set()
        found: list[Finding] = []
        for project_id in sorted(chosen):
            mine = [i for i in items if owner.get(i.source, NO_PROJECT) == project_id]
            analyzed |= {i.id for i in mine}
            found += classifier.analyze(
                mine, [m for m in meetings if owner.get(m.source, NO_PROJECT) == project_id]
            )
        with DATA_LOCK:  # results may have been deleted or moved while the LLM was working
            others = [f for f in load_findings() if not analyzed & set(f.item_ids)]
            found = separate_findings(found)
            save_findings(separate_findings(others) + found)
    return found
