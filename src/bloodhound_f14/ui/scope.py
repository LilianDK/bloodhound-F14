"""The project chosen in the sidebar, and the data that belongs to it."""

from __future__ import annotations

import streamlit as st

from bloodhound_f14.documents import ProcessedDocument, load_processed
from bloodhound_f14.items import Finding, Item, Meeting, load_findings, load_items, load_meetings
from bloodhound_f14.projects import (
    NO_PROJECT,
    NO_PROJECT_NAME,
    Project,
    document_projects,
    load_projects,
)
from bloodhound_f14.ui.language import t

_KEY = "project"
_NEXT = "project_next"  # chosen by a page, applied before the selectbox is drawn again


def project_select() -> None:
    """Selectbox in the sidebar. "No project" is offered while documents have none."""
    names = {p.id: p.name for p in load_projects()}
    owner = document_projects()
    if not names or any(d.name not in owner for d in load_processed()):
        names[NO_PROJECT] = t(NO_PROJECT_NAME)
    wanted = st.session_state.pop(_NEXT, st.session_state.get(_KEY))
    # Setting the value again on every run keeps the choice when the list of projects changes.
    st.session_state[_KEY] = wanted if wanted in names else next(iter(names))
    st.sidebar.selectbox(t("Project"), list(names), format_func=names.get, key=_KEY)


def choose(project_id: str) -> None:
    """Switch to a project with the next run."""
    st.session_state[_NEXT] = project_id


def project_id() -> str:
    """Id of the chosen project, or NO_PROJECT."""
    return st.session_state.get(_KEY, NO_PROJECT)


def project() -> Project | None:
    """The chosen project, or None for "No project"."""
    return next((p for p in load_projects() if p.id == project_id()), None)


def project_name() -> str:
    """Name of the chosen project."""
    chosen = project()
    return chosen.name if chosen else t(NO_PROJECT_NAME)


def key(name: str) -> str:
    """Widget key per project, so that a choice does not carry over to another project."""
    return f"{name}-{project_id()}" if project_id() else name


def _mine(document: str, owner: dict[str, str]) -> bool:
    return owner.get(document, NO_PROJECT) == project_id()


def documents() -> list[ProcessedDocument]:
    """Processed documents of the project, newest first."""
    owner = document_projects()
    return [d for d in load_processed() if _mine(d.name, owner)]


def meetings() -> list[Meeting]:
    """Meetings of the project."""
    owner = document_projects()
    return [m for m in load_meetings() if _mine(m.source, owner)]


def items() -> list[Item]:
    """Results of the project."""
    owner = document_projects()
    return [i for i in load_items() if _mine(i.source, owner)]


def findings() -> list[Finding]:
    """Findings between results of the project."""
    mine = {i.id for i in items()}
    return [f for f in load_findings() if mine.issuperset(f.item_ids)]
