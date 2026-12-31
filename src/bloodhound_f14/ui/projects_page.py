"""Create projects, link them to docsi projects and assign documents."""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from bloodhound_f14.documents import load_processed
from bloodhound_f14.projects import (
    MAX_NAME,
    NO_PROJECT,
    NO_PROJECT_NAME,
    Project,
    document_projects,
    load_projects,
)
from bloodhound_f14.ui import scope
from bloodhound_f14.ui.api_client import (
    API_ERRORS,
    analyze_project,
    api_url,
    assign_documents,
    delete_project,
    docsi_status,
    error_detail,
    save_project,
)
from bloodhound_f14.ui.findings import plain
from bloodhound_f14.ui.language import message, t

NOT_LINKED = "Not linked"


def projects_page() -> None:
    """The "Projects" view."""
    st.title(t("Projects"))
    st.caption(
        t(
            "Each project has its own documents, timeline and findings. Results of different "
            "projects are never compared. Link a project to a docsi project to send its results "
            "there."
        )
    )
    if flash := st.session_state.pop("projects_flash", None):
        st.success(flash)
    if warning := st.session_state.pop("projects_warning", None):
        st.warning(warning)
    docsi = _docsi_projects()
    projects = load_projects()
    _new_project(docsi)
    for project in projects:
        _project(project, docsi)
    _assign(projects)


def _docsi_projects() -> dict[str, str] | None:
    """id -> name of the docsi projects, or None if docsi is not connected."""
    try:
        status = docsi_status()
    except API_ERRORS as exc:
        st.error(t("The API at {url} did not answer ({error}).", url=api_url(), error=exc))
        return None
    if not status["configured"]:
        st.info(t("docsi is not connected. Set DOCSI_URL and DOCSI_API_KEY for the API."))
        return None
    if status["error"]:
        st.warning(
            message(status["error"]) + ". " + t("The docsi projects shown are the last known ones.")
        )
    return {p["id"]: p["name"] for p in status["projects"]}


def _call(action: Callable, *args) -> dict | list | None:
    """Run a change through the API; show the reason and return None if it did not work."""
    try:
        return action(*args)
    except API_ERRORS as exc:
        detail = error_detail(exc)
        reason = (
            message(detail)
            if detail
            else t("the API at {url} did not answer ({error})", url=api_url(), error=exc)
        )
        st.error(t("Not saved: {reason}", reason=plain(reason)))
        return None


def _done(text: str) -> None:
    st.session_state["projects_flash"] = text
    st.rerun()


def _docsi_select(docsi: dict[str, str] | None, project: Project | None, key: str) -> str:
    """Choice of the docsi project. Returns its id, or "" if not linked."""
    linked = project.docsi if project else None
    options = {"": t(NOT_LINKED), **(docsi or {})}
    if linked:
        options.setdefault(linked.id, linked.name)
    return st.selectbox(
        t("docsi project"),
        list(options),
        index=list(options).index(linked.id) if linked else 0,
        format_func=options.get,
        disabled=docsi is None,
        key=key,
    )


def _new_project(docsi: dict[str, str] | None) -> None:
    form_round = st.session_state.get("project_round", 0)  # new form key = empty form
    with st.form(f"new-project-{form_round}"):
        name_col, docsi_col, button_col = st.columns([3, 3, 1], vertical_alignment="bottom")
        name = name_col.text_input(
            t("New project"), max_chars=MAX_NAME, placeholder=t("e.g. Web shop")
        )
        with docsi_col:
            docsi_id = _docsi_select(docsi, None, f"new-docsi-{form_round}")
        created = button_col.form_submit_button(t("Create"), type="primary", width="stretch")
    if created and (project := _call(save_project, name, docsi_id)):
        st.session_state["project_round"] = form_round + 1
        scope.choose(project["id"])
        _done(t("Created {project}.", project=plain(project["name"])))


def _project(project: Project, docsi: dict[str, str] | None) -> None:
    target = f"docsi: {plain(project.docsi.name)}" if project.docsi else t("not linked to docsi")
    count = len(project.documents)
    documents = t("{n} document(s)", n=count)
    with st.expander(f"**{plain(project.name)}** · {documents} · {target}"):
        name_col, docsi_col = st.columns(2)
        name = name_col.text_input(
            t("Name"), value=project.name, max_chars=MAX_NAME, key=f"name-{project.id}"
        )
        with docsi_col:
            docsi_id = _docsi_select(docsi, project, f"docsi-{project.id}")
        save, analyze, delete, _ = st.columns([1, 1, 1, 2])
        saved = save.button(t("Save"), key=f"save-{project.id}", type="primary", width="stretch")
        if saved and _call(save_project, name, docsi_id, project.id):
            _done(t("Saved {project}.", project=plain(name)))
        if analyze.button(t("Analyze again"), key=f"analyze-{project.id}", width="stretch"):
            _analyze(project.id, t("Analyzed {project}.", project=plain(project.name)))
        if delete.button(t("🗑 Delete"), key=f"delete-{project.id}", width="stretch"):
            _confirm_delete(project)


def _confirm_delete(project: Project) -> None:
    st.dialog(t("Delete project"))(_delete)(project)


def _delete(project: Project) -> None:
    st.write(
        t(
            "Delete **{project}**? Its {n} document(s) and their results stay in bloodhound, "
            'under "{no_project}".',
            project=plain(project.name),
            n=len(project.documents),
            no_project=t(NO_PROJECT_NAME),
        )
    )
    left, right = st.columns(2)
    confirmed = left.button(t("Delete"), type="primary", width="stretch")
    if confirmed and _call(delete_project, project.id):
        _done(t("Deleted {project}.", project=plain(project.name)))
    if right.button(t("Cancel"), width="stretch"):
        st.rerun()


def _analyze(project_id: str, done: str) -> None:
    """Compare the results of a project again and rerun with the message `done`."""
    try:
        with st.spinner(t("Looking for conflicts and repeats with the LLM ...")):
            analyze_project(project_id)
    except API_ERRORS as exc:
        st.session_state["projects_warning"] = (
            done
            + " "
            + t(
                "The analysis did not finish ({error}), so conflicts may be missing. "
                'Use "Analyze again" once the LLM is available.',
                error=exc,
            )
        )
        st.rerun()
    _done(done)


def _assign(projects: list[Project]) -> None:
    """Move documents from one project (or none) to another."""
    documents = load_processed()
    if not projects or not documents:
        return
    st.subheader(t("Assign documents"))
    owner = document_projects()
    names = {NO_PROJECT: t(NO_PROJECT_NAME), **{p.id: p.name for p in projects}}
    filled = {owner.get(d.name, NO_PROJECT) for d in documents}
    left, right = st.columns(2)
    sources = [i for i in names if i in filled]
    source = left.selectbox(t("From"), sources, format_func=names.get, key="assign_from")
    targets = [i for i in names if i != source]
    current = scope.project_id()
    target = right.selectbox(
        t("To"),
        targets,
        index=targets.index(current) if current in targets else 0,
        format_func=names.get,
        key=scope.key(f"assign_to-{source}"),
    )
    chosen = st.multiselect(
        t("Documents"),
        [d.name for d in documents if owner.get(d.name, NO_PROJECT) == source],
        key=f"assign_documents-{source}",
    )
    move = st.button(
        t("Move ({n})", n=len(chosen)), key="assign_move", type="primary", disabled=not chosen
    )
    if move and _call(assign_documents, chosen, target) is not None:
        _analyze(
            target,
            t(
                "Moved {n} document(s) to {project}.",
                n=len(chosen),
                project=plain(names[target]),
            ),
        )
