"""FastAPI service: extraction, classification, processing and the document store.

Start with:  bloodhound-f14-api   (or: uvicorn bloodhound_f14.api:app --reload)
Docs:        http://127.0.0.1:8000/docs

The endpoints are a thin layer over `pipeline`, `store` and `classify`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from bloodhound_f14 import __version__, docsi, paths, projects, translations
from bloodhound_f14.bilingual import language
from bloodhound_f14.classify import Classifier
from bloodhound_f14.config import settings
from bloodhound_f14.documents import load_processed
from bloodhound_f14.extract import extract_text
from bloodhound_f14.items import Finding, load_findings
from bloodhound_f14.llm import llm_status
from bloodhound_f14.pipeline import (
    BatchOutcome,
    DocumentExists,
    UnsupportedFileType,
    analyze_all,
    check_input,
    process_pages,
    save_input,
)
from bloodhound_f14.projects import Project, UnknownProject
from bloodhound_f14.store import delete_document, media_type, original_path
from bloodhound_f14.transfers import DocsiProject


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Translate protocols in the background while the API runs."""
    translations.worker.start()
    yield
    translations.worker.stop()


app = FastAPI(title="bloodhound-f14", version=__version__, lifespan=lifespan)


# ---- response models -------------------------------------------------------------------------
class ExtractionResult(BaseModel):
    """Text extracted from one file."""

    name: str  # file name
    title: str  # title found in the file
    text: str  # extracted text


class ItemResult(BaseModel):
    """One result (decision, risk, ...) found in a document."""

    type: str  # decision, assumption, risk, requirement, action item or issue
    text: str  # what was decided, required, ...
    date: date  # date of the result, by default the meeting date
    topic: str  # topic the result belongs to
    quote: str = ""  # passage of the document the result was taken from


class ClassificationResult(BaseModel):
    """What the LLM found in one text."""

    topics: list[str]  # topics the text covers
    is_meeting_documentation: bool  # whether the text documents a meeting
    confidence: float  # how sure the LLM is about that, 0 to 1
    reason: str  # why the LLM decided so
    meeting_date: date | None = None  # date of the meeting, if found
    items: list[ItemResult] = []  # results found in meeting documentation
    situation: list[str] = []  # summary, bullet points on the situation
    complication: list[str] = []  # summary, bullet points on the complication
    solution: list[str] = []  # summary, bullet points on the solution
    unread: int = 0  # percent of the text the model could not read


class ClassifyRequest(BaseModel):
    """Body of POST /classify."""

    text: str  # text to classify


class FindingResult(BaseModel):
    """A conflict, repeat or relation between results."""

    kind: str  # inconsistency | duplicate | relation
    topic: str  # one topic, or "A ↔ B" across topics
    item_ids: list[str]  # ids of the linked results
    explanation: str  # written by the LLM

    @classmethod
    def of(cls, f: Finding) -> FindingResult:
        return cls(**f.to_dict())


class BatchResult(BaseModel):
    """Outcome of processing several documents."""

    processed: list[str]  # names of the processed documents
    output_dir: str  # folder with the extracted texts and answers
    findings: list[FindingResult] = []  # conflicts, repeats and relations found

    @classmethod
    def of(cls, outcome: BatchOutcome) -> BatchResult:
        return cls(
            processed=outcome.processed,
            output_dir=outcome.output_dir,
            findings=[FindingResult.of(f) for f in outcome.findings],
        )


class DeletionResult(BaseModel):
    """What was removed together with a document."""

    document: str  # name of the document
    original: bool  # the stored original was removed
    items: int  # number of results removed
    meetings: int  # number of meetings removed
    findings: int  # number of findings removed


class ProtocolBlock(BaseModel):
    """One heading, list entry or paragraph of a protocol."""

    kind: str  # h2, li or p
    text: str  # in the requested language, or in the original if not translated yet


class Translation(BaseModel):
    """Lineage of one translation."""

    source: str  # language the text was written in, "de" or "en"
    de: str  # German version
    en: str  # English version
    at: str  # when it was translated (UTC)
    model: str  # model that translated it
    prompt_version: str  # version of the prompt
    hash: str  # fingerprint of the source, also in the server log


class ProtocolResult(BaseModel):
    """A protocol written in the UI, in one of the two languages."""

    source: str  # language it was written in, "de" or "en"
    blocks: list[ProtocolBlock]  # its text
    waiting: int  # number of texts without a translation so far
    log: list[Translation]  # lineage, newest first


class LLMResult(BaseModel):
    """Configured LLM and whether it can be used."""

    model: str  # configured model
    host: str  # URL of the local LLM server
    reachable: bool  # the server answered
    model_available: bool  # the model is installed and ready
    error: str = ""  # why the LLM cannot be used
    provider: str = "ollama"  # "ollama" or "openai"


class DocsiProjectResult(BaseModel):
    """A docsi project that results can be sent to."""

    id: str  # id of the project in docsi
    name: str  # name of the project in docsi

    @classmethod
    def of(cls, p: DocsiProject) -> DocsiProjectResult:
        return cls(**p.to_dict())


class ProjectResult(BaseModel):
    """A bloodhound project."""

    id: str  # id of the project
    name: str  # name of the project
    docsi: DocsiProjectResult | None = None  # the docsi project its results are sent to
    documents: list[str] = []  # names of its documents

    @classmethod
    def of(cls, p: Project) -> ProjectResult:
        return cls(**p.to_dict())


class ProjectRequest(BaseModel):
    """Body to create or change a project."""

    name: str  # name of the project
    docsi_id: str = ""  # "" = not linked


class AssignRequest(BaseModel):
    """Body of POST /projects/assign."""

    documents: list[str]  # names of the documents to assign
    project_id: str  # "" = no project


class DocsiResult(BaseModel):
    """Whether results can be sent to docsi, and to which projects."""

    configured: bool  # a docsi server is set up
    projects: list[DocsiProjectResult] = []  # docsi projects the key may write to
    error: str = ""  # why docsi could not be asked; `projects` is then the last known list


class SendRequest(BaseModel):
    """Body of POST /docsi/send: the chosen results of one meeting."""

    source: str  # document name of the meeting
    project_id: str  # id of the docsi project
    item_ids: list[str]  # ids of the chosen results


class SendResult(BaseModel):
    """Outcome of sending. If not `sent`, the results are kept as "not transferred yet"."""

    sent: bool  # docsi accepted the results
    count: int  # number of results
    error: str = ""  # why docsi did not accept them


@lru_cache
def get_classifier() -> Classifier:
    """The LLM classifier; override in tests via app.dependency_overrides."""
    return Classifier()


@app.exception_handler(UnknownProject)
def unknown_project(_: Request, exc: UnknownProject) -> JSONResponse:
    """404 wherever a project id does not exist."""
    return JSONResponse(status_code=404, content={"detail": str(exc)})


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
def analyze(
    project: Annotated[list[str] | None, Query()] = None,
    classifier: Classifier = Depends(get_classifier),
) -> list[FindingResult]:
    """Re-run the analysis: conflicts, repeats and relations within each project, or only within
    the given ones (`project=` with an empty value: documents without a project)."""
    return [FindingResult.of(f) for f in analyze_all(classifier, project)]


@app.get("/findings", response_model=list[FindingResult])
def findings() -> list[FindingResult]:
    """Findings (conflicts, repeats, relations) from the last analysis."""
    return [FindingResult.of(f) for f in load_findings()]


# ---- document store --------------------------------------------------------------------------
@app.post("/documents", response_model=BatchResult)
def upload_documents(
    files: list[UploadFile],
    classify: bool = True,
    project: str | None = None,
    classifier: Classifier = Depends(get_classifier),
) -> BatchResult:
    """Upload Confluence HTML exports: saved to input/confluence and the document store, then
    processed like /confluence/process (only the uploaded files). They go to `project`; without
    it, known documents stay where they are and new ones get no project."""
    if project:
        projects.get_project(project)
    pages = []
    # Check all files first, so that one bad file does not leave the others half uploaded.
    for step in (
        lambda f: check_input(f.filename or "", project),
        lambda f: pages.append(save_input(f.filename or "", f.file.read(), project)),
    ):
        try:
            for file in files:
                step(file)
        except UnsupportedFileType as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        except DocumentExists as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except UnknownProject:
            raise
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    translations.worker.wake()
    return BatchResult.of(process_pages(pages, classifier if classify else None))


@app.get("/documents/{name}/original")
def get_original(name: str) -> FileResponse:
    """The original file of a processed document, as it was uploaded."""
    path = original_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail=f"No original stored for {name}")
    return FileResponse(path, media_type=media_type(name))


@app.get("/documents/{name}/protocol", response_model=ProtocolResult)
def get_protocol(name: str, x_language: Annotated[str | None, Header()] = None) -> ProtocolResult:
    """A protocol written in the UI in the language of the header `X-Language` (de or en), with
    the lineage of its translations. 404 for uploaded documents, they are not translated."""
    path = original_path(name)
    found = path and translations.of_protocol(name, path.read_bytes(), language(x_language))
    if not found:
        raise HTTPException(status_code=404, detail=f"{name} was not written in bloodhound")
    return ProtocolResult(**found)


@app.delete("/documents/{name}", response_model=DeletionResult)
def remove_document(name: str) -> DeletionResult:
    """Delete a document: its original, its entry in the list and its results on the timeline."""
    try:
        deletion = delete_document(name)
        translations.worker.wake()  # removes its translations as well
        return DeletionResult(**deletion.__dict__)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---- projects --------------------------------------------------------------------------------
@app.get("/projects", response_model=list[ProjectResult])
def list_projects() -> list[ProjectResult]:
    """All projects with their documents and the docsi project they are linked to."""
    return [ProjectResult.of(p) for p in projects.load_projects()]


@app.post("/projects", response_model=ProjectResult)
def create_project(req: ProjectRequest) -> ProjectResult:
    """Create a project."""
    try:
        return ProjectResult.of(projects.create_project(req.name, req.docsi_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/projects/assign", response_model=list[ProjectResult])
def assign_documents(req: AssignRequest) -> list[ProjectResult]:
    """Move documents to a project. Run POST /analyze for it afterwards to compare them."""
    known = {d.name for d in load_processed()}
    if unknown := [d for d in req.documents if d not in known]:
        raise HTTPException(status_code=404, detail=f"Unknown document: {unknown[0]}")
    projects.assign_documents(req.documents, req.project_id)
    return list_projects()


@app.put("/projects/{project_id}", response_model=ProjectResult)
def update_project(project_id: str, req: ProjectRequest) -> ProjectResult:
    """Rename a project and set the docsi project it is linked to."""
    try:
        return ProjectResult.of(projects.update_project(project_id, req.name, req.docsi_id))
    except UnknownProject:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, str]:
    """Delete a project. Its documents and results stay, without a project."""
    projects.delete_project(project_id)
    return {"deleted": project_id}


# ---- docsi -----------------------------------------------------------------------------------
@app.get("/docsi", response_model=DocsiResult)
def docsi_status() -> DocsiResult:
    """Whether docsi is configured and the projects its key may write to."""
    if not docsi.configured():
        return DocsiResult(configured=False)
    projects, error = docsi.list_projects()
    return DocsiResult(
        configured=True, projects=[DocsiProjectResult.of(p) for p in projects], error=error
    )


@app.post("/docsi/send", response_model=SendResult)
def docsi_send(req: SendRequest) -> SendResult:
    """Send chosen results of a meeting to the inbox of a docsi project (also to retry)."""
    try:
        return SendResult(**docsi.send(req.source, req.project_id, req.item_ids).__dict__)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
