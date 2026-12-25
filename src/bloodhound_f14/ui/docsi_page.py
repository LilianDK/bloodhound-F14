"""Choose results of a meeting and send them to a docsi project; retry what did not arrive."""

from __future__ import annotations

import streamlit as st

from bloodhound_f14.docsi import PRESELECTED_TERMS, SENDABLE_TERMS
from bloodhound_f14.items import Finding, Item, Meeting
from bloodhound_f14.timeline_palette import TERM_LABELS
from bloodhound_f14.transfers import Transfer, load_transfers
from bloodhound_f14.ui import scope
from bloodhound_f14.ui.api_client import API_ERRORS, api_url, docsi_status, send_to_docsi
from bloodhound_f14.ui.findings import plain


def docsi_page() -> None:
    """The "Send to docsi" view."""
    st.title("Send results to docsi")
    st.caption(
        "Choose the results of a meeting that belong in the documentation. They arrive in the "
        "inbox of the docsi project, where a person decides about each one. Nothing is sent "
        "automatically. Action items stay in bloodhound."
    )
    if flash := st.session_state.pop("docsi_flash", None):
        st.success(flash)
    try:
        status = docsi_status()
    except API_ERRORS as exc:
        st.error(f"The API at {api_url()} did not answer ({exc}).")
        return
    if not status["configured"]:
        st.info("docsi is not connected. Set DOCSI_URL and DOCSI_API_KEY for the API.")
        return
    if status["error"]:
        st.warning(f"{status['error']}. You can still choose results and send them again later.")

    meetings = sorted(scope.meetings(), key=lambda m: (m.date, m.source), reverse=True)
    projects, transfers = status["projects"], load_transfers()
    if (project := scope.project()) is not None:  # its results go to the linked project only
        if project.docsi is None:
            st.info(
                f"{plain(project.name)} is not linked to a docsi project yet. "
                'Choose one in the view "Projects".'
            )
            return
        linked = project.docsi.id
        projects = [p for p in projects if p["id"] == linked]
        transfers = [t for t in transfers if t.project.id == linked]
        if not projects:
            st.warning(
                f"The key is not valid for the docsi project {plain(project.docsi.name)}. Allow "
                'it in the inbox of that project, or choose another one in the view "Projects".'
            )
            return
    _open_transfers(transfers, {m.source: m for m in meetings})
    if not meetings:
        st.info("No meetings yet.")
        return
    if not projects:
        st.info("The key is not valid for any docsi project yet.")
        return
    _choose_and_send(meetings, projects, transfers)


def _send(source: str, project: dict, item_ids: list[str]) -> None:
    """Send and rerun, so that the page shows the new state."""
    try:
        result = send_to_docsi(source, project["id"], item_ids)
    except API_ERRORS as exc:
        st.error(f"Not sent: the API at {api_url()} did not accept the request ({exc}).")
        return
    if result["sent"]:
        st.session_state["docsi_flash"] = f"Sent {result['count']} result(s) to {project['name']}."
    st.rerun()  # if it failed, the page lists the results as not transferred yet


def _open_transfers(transfers: list[Transfer], meetings: dict[str, Meeting]) -> None:
    """What did not arrive, per meeting and project, each with a button to retry."""
    groups: dict[tuple[str, str], list[Transfer]] = {}
    for t in transfers:
        if not t.sent and t.source in meetings:
            groups.setdefault((t.source, t.project.id), []).append(t)
    for (source, project_id), waiting in groups.items():
        project = waiting[0].project
        with st.container(border=True):
            text, button = st.columns([5, 1], vertical_alignment="center")
            text.markdown(
                f"**Not transferred yet:** {len(waiting)} result(s) of "
                f"{plain(meetings[source].title)} for {plain(project.name)}. "
                f"{plain(waiting[-1].error)}."
            )
            if button.button("Retry", key=f"retry-{source}-{project_id}", width="stretch"):
                _send(source, project.to_dict(), [t.item_id for t in waiting])


def _choose_and_send(
    meetings: list[Meeting], projects: list[dict], transfers: list[Transfer]
) -> None:
    left, right = st.columns(2)
    by_source = {m.source: m for m in meetings}
    source = left.selectbox(
        "Meeting",
        list(by_source),
        format_func=lambda s: f"{by_source[s].date:%Y-%m-%d} {by_source[s].title}",
        key=scope.key("docsi_meeting"),
    )
    by_id = {p["id"]: p for p in projects}
    project_id = right.selectbox(
        "docsi project",
        list(by_id),
        format_func=lambda i: by_id[i]["name"],
        key=scope.key("docsi_project"),
        disabled=scope.project() is not None,
        help='Set in the view "Projects".' if scope.project() else None,
    )
    items = {i.id: i for i in scope.items() if i.source == source and i.term in SENDABLE_TERMS}
    if not items:
        st.info("This meeting has no results that can be sent.")
        return
    findings = [f for f in scope.findings() if f.kind == "inconsistency"]
    state = {t.item_id: t for t in transfers if t.project.id == project_id}
    ordered = sorted(items.values(), key=lambda i: SENDABLE_TERMS.index(i.term))
    chosen = [i.id for i in ordered if _result(i, project_id, state.get(i.id), findings)]
    if st.button(f"Send to docsi ({len(chosen)})", type="primary", disabled=not chosen):
        _send(source, by_id[project_id], chosen)


def _result(
    item: Item, project_id: str, transfer: Transfer | None, findings: list[Finding]
) -> bool:
    """One result with its checkbox. Returns whether it is chosen."""
    status = "new" if transfer is None else "sent" if transfer.sent else "open"
    chosen = st.checkbox(
        f"**{TERM_LABELS[item.term]}:** {plain(item.text)}",
        value=status == "new" and item.term in PRESELECTED_TERMS,
        key=f"docsi-{project_id}-{item.id}-{status}",  # new state = fresh checkbox
    )
    notes = [f"“{plain(item.quote)}”"] if item.quote else []
    if transfer is not None:
        notes.append(
            f"✓ Sent {transfer.at:%Y-%m-%d %H:%M}" if transfer.sent else "Not transferred yet"
        )
    notes += [f"⚠️ Conflict: {plain(f.explanation)}" for f in findings if item.id in f.item_ids]
    if notes:
        st.caption("  \n".join(notes))
    return chosen
