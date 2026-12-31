"""Projects: every document belongs to one project or to none (data/projects.json).

Timeline, results and findings are separate per project. A project can be linked to one docsi
project, the only one its results are then sent to.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace

from bloodhound_f14 import paths
from bloodhound_f14.items import Finding, load_findings, load_items, save_findings
from bloodhound_f14.jsonstore import DATA_LOCK, load_records, save_records
from bloodhound_f14.transfers import DocsiProject, load_docsi_projects

NO_PROJECT = ""  # used as project id for documents without a project
NO_PROJECT_NAME = "No project"
MAX_NAME = 100


class UnknownProject(ValueError):
    """There is no project with this id."""


@dataclass(frozen=True)
class Project:
    """A bloodhound project with its documents."""

    id: str  # id of the project
    name: str  # name of the project
    docsi: DocsiProject | None = None  # where its results are sent
    documents: tuple[str, ...] = ()  # document names

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "docsi": self.docsi.to_dict() if self.docsi else None,
            "documents": list(self.documents),
        }

    @classmethod
    def from_dict(cls, d: dict) -> Project:
        linked = DocsiProject.from_dict(d["docsi"]) if d.get("docsi") else None
        return cls(d["id"], d["name"], linked, tuple(d.get("documents", ())))


# ---- reading ---------------------------------------------------------------------------------
def load_projects() -> list[Project]:
    """All projects, sorted by name."""
    projects = load_records(paths.PROJECTS_FILE, Project.from_dict)
    return sorted(projects, key=lambda p: p.name.casefold())


def get_project(project_id: str) -> Project:
    """The project with this id; raises UnknownProject."""
    for p in load_projects():
        if p.id == project_id:
            return p
    raise UnknownProject("This project does not exist")


def project_of(document: str) -> Project | None:
    """The project a document belongs to, or None."""
    return next((p for p in load_projects() if document in p.documents), None)


def document_projects() -> dict[str, str]:
    """document name -> project id. Documents without a project are missing."""
    return {name: p.id for p in load_projects() for name in p.documents}


# ---- changing --------------------------------------------------------------------------------
def create_project(name: str, docsi_id: str = "") -> Project:
    """Add a project, optionally linked to a docsi project."""
    with DATA_LOCK:
        projects = load_projects()
        project = Project(uuid.uuid4().hex[:12], _free_name(name, projects), _linked(docsi_id))
        _save([*projects, project])
    return project


def update_project(project_id: str, name: str, docsi_id: str) -> Project:
    """Rename a project and set its docsi project ("" = not linked)."""
    with DATA_LOCK:
        old = get_project(project_id)
        others = [p for p in load_projects() if p.id != project_id]
        project = replace(
            old, name=_free_name(name, others), docsi=_linked(docsi_id, current=old.docsi)
        )
        _save([*others, project])
    return project


def delete_project(project_id: str) -> None:
    """Remove a project. Its documents and results stay, without a project."""
    with DATA_LOCK:
        get_project(project_id)
        _save(p for p in load_projects() if p.id != project_id)


def assign_documents(names: Collection[str], project_id: str) -> None:
    """Move documents to a project (NO_PROJECT = out of any project)."""
    with DATA_LOCK:
        if project_id != NO_PROJECT:
            get_project(project_id)
        before = load_projects()
        after = []
        for p in before:
            documents = [d for d in p.documents if d not in names or p.id == project_id]
            if p.id == project_id:
                documents += [n for n in dict.fromkeys(names) if n not in documents]
            after.append(replace(p, documents=tuple(documents)))
        if after == before:
            return
        _save(after)
        findings = load_findings()
        separated = separate_findings(findings)
        if separated != findings:
            save_findings(separated)


def separate_findings(findings: Iterable[Finding]) -> list[Finding]:
    """Findings never link results of different projects: each is reduced to the results of one
    project, and dropped if fewer than two are left. Results that no longer exist are removed."""
    owner = document_projects()
    project_by_item = {i.id: owner.get(i.source, NO_PROJECT) for i in load_items()}
    separated = []
    for f in findings:
        groups: dict[str, list[str]] = {}
        for item_id in f.item_ids:
            if item_id in project_by_item:
                groups.setdefault(project_by_item[item_id], []).append(item_id)
        separated += [replace(f, item_ids=tuple(g)) for g in groups.values() if len(g) >= 2]
    return separated


def _save(projects: Iterable[Project]) -> None:
    save_records(projects, paths.PROJECTS_FILE)


def _free_name(name: str, others: list[Project]) -> str:
    name = " ".join(name.split())
    if not name:
        raise ValueError("Please enter a name for the project")
    if len(name) > MAX_NAME:
        raise ValueError(f"The name can have at most {MAX_NAME} characters")
    if name.casefold() in {NO_PROJECT_NAME.casefold(), *(p.name.casefold() for p in others)}:
        raise ValueError(f"There is already a project called {name}")
    return name


def _linked(docsi_id: str, current: DocsiProject | None = None) -> DocsiProject | None:
    if not docsi_id:
        return None
    known = [*load_docsi_projects(), *([current] if current else [])]
    for p in known:
        if p.id == docsi_id:
            return p
    raise ValueError("Unknown docsi project")
