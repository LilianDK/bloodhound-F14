"""FastAPI service: extraction, classification, processing and the document store.

Start with:  bloodhound-f14-api   (or: uvicorn bloodhound_f14.api:app --reload)
Docs:        http://127.0.0.1:8000/docs

The endpoints are a thin layer over `pipeline`, `store` and `classify`.
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from bloodhound_f14 import __version__, docsi, paths
from bloodhound_f14.classify import Classifier
from bloodhound_f14.config import settings
from bloodhound_f14.extract import extract_text
from bloodhound_f14.items import Finding, load_findings
from bloodhound_f14.llm import llm_status
from bloodhound_f14.pipeline import (
    BatchOutcome,
    UnsupportedFileType,
    analyze_all,
    process_pages,
    save_input,
)
from bloodhound_f14.store import delete_document, media_type, original_path
from bloodhound_f14.transfers import Project

app = FastAPI(title="bloodhound-f14", version=__version__)


# ---- response models -------------------------------------------------------------------------
class ExtractionResult(BaseModel):
    """Text extracted from one file."""

    name: str
    title: str
    text: str


class ItemResult(BaseModel):
    """One result (decision, risk, ...) found in a document."""

    type: str
    text: str
    date: date
    topic: str
    quote: str = ""


class ClassificationResult(BaseModel):
    """What the LLM found in one text."""

    topics: list[str]
    is_meeting_documentation: bool
    confidence: float
    reason: str
    meeting_date: date | None = None
    items: list[ItemResult] = []
    situation: list[str] = []
    complication: list[str] = []
    solution: list[str] = []
    unread: int = 0  # percent of the text the model could not read


class ClassifyRequest(BaseModel):
    """Body of POST /classify."""

    text: str


class FindingResult(BaseModel):
    """A conflict, repeat or relation between results."""

    kind: str  # inconsistency | duplicate | relation
    topic: str  # one topic, or "A ↔ B" across topics
    item_ids: list[str]
    explanation: str  # written by the LLM

    @classmethod
    def of(cls, f: Finding) -> FindingResult:
        return cls(**f.to_dict())


class BatchResult(BaseModel):
    """Outcome of processing several documents."""

    processed: list[str]
    output_dir: str
    findings: list[FindingResult] = []

    @classmethod
    def of(cls, outcome: BatchOutcome) -> BatchResult:
        return cls(
            processed=outcome.processed,
            output_dir=outcome.output_dir,
            findings=[FindingResult.of(f) for f in outcome.findings],
        )


class DeletionResult(BaseModel):
    """What was removed together with a document."""

    document: str
    original: bool
    items: int
    meetings: int
    findings: int


class LLMResult(BaseModel):
    """Configured LLM and whether it can be used."""

    model: str
    host: str
    reachable: bool
    model_available: bool
    error: str = ""
    provider: str = "ollama"


class ProjectResult(BaseModel):
    """A docsi project that results can be sent to."""

    id: str
    name: str

    @classmethod
    def of(cls, p: Project) -> ProjectResult:
        return cls(**p.to_dict())


class DocsiResult(BaseModel):
    """Whether results can be sent to docsi, and to which projects."""

    configured: bool
    projects: list[ProjectResult] = []
    error: str = ""  # why docsi could not be asked; `projects` is then the last known list


class SendRequest(BaseModel):
    """Body of POST /docsi/send: the chosen results of one meeting."""

    source: str
    project_id: str
    item_ids: list[str]


class SendResult(BaseModel):
    """Outcome of sending. If not `sent`, the results are kept as "not transferred yet"."""

    sent: bool
    count: int
    error: str = ""


@lru_cache
def get_classifier() -> Classifier:
    """The LLM classifier; override in tests via app.dependency_overrides."""
    return Classifier()


# ---- status ----------------------------------------------------------------------------------
@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check plus the configured model and extractor."""
    cfg = settings()
    return {
        "status": "ok",
        "version": __version__,
        "model": cfg.llm_model,
        "llm_provider": cfg.llm_provider,
        "extractor": cfg.extractor_url or "built-in",
    }


@app.get("/llm", response_model=LLMResult)
def llm() -> LLMResult:
    """Which LLM is configured and whether the local LLM server and the model are available."""
    return LLMResult(**llm_status().__dict__)


# ---- single steps ----------------------------------------------------------------------------
@app.post("/extract", response_model=ExtractionResult)
async def extract_upload(file: UploadFile) -> ExtractionResult:
    """Upload one HTML file and get its extracted text back (the built-in extractor).

    This is also the contract an external extractor service has to follow, see
    docs/extractor-service.md."""
    if not (file.filename or "").lower().endswith(paths.HTML_SUFFIXES):
        raise HTTPException(status_code=415, detail="Only .html/.htm files are supported")
    html = (await file.read()).decode("utf-8", errors="replace")
    return ExtractionResult(**extract_text(html, file.filename or "").__dict__)


@app.post("/classify", response_model=ClassificationResult)
def classify(req: ClassifyRequest, classifier: Classifier = Depends(get_classifier)):
    """Classify a text: topics, meeting yes/no, results and S/C/S summary."""
    return ClassificationResult(**classifier.classify(req.text).to_json())


# ---- batch processing ------------------------------------------------------------------------
@app.get("/confluence", response_model=list[str])
def list_confluence() -> list[str]:
    """Names of the Confluence HTML files waiting in input/confluence."""
    root = paths.CONFLUENCE_DIR
    return [p.relative_to(root).as_posix() for p in paths.list_confluence_pages(root)]


@app.post("/confluence/process", response_model=BatchResult)
def process_confluence(
    classify: bool = True, classifier: Classifier = Depends(get_classifier)
) -> BatchResult:
    """Run the pipeline for every file in input/confluence (`classify=false`: extract only)."""
    pages = paths.list_confluence_pages(paths.CONFLUENCE_DIR)
    return BatchResult.of(process_pages(pages, classifier if classify else None))


@app.post("/analyze", response_model=list[FindingResult])
def analyze(classifier: Classifier = Depends(get_classifier)) -> list[FindingResult]:
    """Re-run the analysis over all results: conflicts, repeats and relations."""
    return [FindingResult.of(f) for f in analyze_all(classifier)]


@app.get("/findings", response_model=list[FindingResult])
def findings() -> list[FindingResult]:
    """Findings (conflicts, repeats, relations) from the last analysis."""
    return [FindingResult.of(f) for f in load_findings()]


# ---- document store --------------------------------------------------------------------------
@app.post("/documents", response_model=BatchResult)
def upload_documents(
    files: list[UploadFile], classify: bool = True, classifier: Classifier = Depends(get_classifier)
) -> BatchResult:
    """Upload Confluence HTML exports: saved to input/confluence and the document store, then
    processed like /confluence/process (only the uploaded files)."""
    pages = []
    for file in files:
        try:
            pages.append(save_input(file.filename or "", file.file.read()))
        except UnsupportedFileType as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return BatchResult.of(process_pages(pages, classifier if classify else None))


@app.get("/documents/{name}/original")
def get_original(name: str) -> FileResponse:
    """The original file of a processed document, as it was uploaded."""
    path = original_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail=f"No original stored for {name}")
    return FileResponse(path, media_type=media_type(name))


@app.delete("/documents/{name}", response_model=DeletionResult)
def remove_document(name: str) -> DeletionResult:
    """Delete a document: its original, its entry in the list and its results on the timeline."""
    try:
        return DeletionResult(**delete_document(name).__dict__)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---- docsi -----------------------------------------------------------------------------------
@app.get("/docsi", response_model=DocsiResult)
def docsi_status() -> DocsiResult:
    """Whether docsi is configured and the projects its key may write to."""
    if not docsi.configured():
        return DocsiResult(configured=False)
    projects, error = docsi.list_projects()
    return DocsiResult(
        configured=True, projects=[ProjectResult.of(p) for p in projects], error=error
    )


@app.post("/docsi/send", response_model=SendResult)
def docsi_send(req: SendRequest) -> SendResult:
    """Send chosen results of a meeting to the inbox of a docsi project (also to retry)."""
    try:
        return SendResult(**docsi.send(req.source, req.project_id, req.item_ids).__dict__)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
