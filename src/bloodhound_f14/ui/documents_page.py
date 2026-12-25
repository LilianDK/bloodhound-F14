"""Processed documents: the list with topics and S/C/S summary, upload, open, delete."""

from __future__ import annotations

from html import escape

import streamlit as st

from bloodhound_f14 import paths, theme
from bloodhound_f14.documents import ProcessedDocument
from bloodhound_f14.pipeline import DocumentExists, save_input
from bloodhound_f14.store import original_path
from bloodhound_f14.ui import scope
from bloodhound_f14.ui.api_client import (
    API_ERRORS,
    api_url,
    delete_via_api,
    error_detail,
    original_url,
    upload_to_api,
)
from bloodhound_f14.ui.findings import plain

DOC_COLUMNS = ("Document name", "Date", "Type", "Topics", "Situation", "Complication", "Solution")
EMPTY_CELL = '<span class="bh-empty">–</span>'
DOCS_CSS = f"""
<style>
  .bh-docs {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
  .bh-docs th {{ text-align: left; font-weight: 600; padding: 8px; opacity: .75;
                border-bottom: 2px solid {theme.rgba(theme.ICE, 0.35)}; }}
  .bh-docs td {{ vertical-align: top; padding: 8px; border-bottom: 1px solid {theme.rgba(theme.ICE, 0.2)}; }}
  .bh-docs th:nth-child(1) {{ width: 13%; }} .bh-docs th:nth-child(2) {{ width: 9%; }}
  .bh-docs th:nth-child(3) {{ width: 6%; }}  .bh-docs th:nth-child(4) {{ width: 12%; }}
  .bh-docs th:nth-child(n+5) {{ width: 20%; }}
  .bh-docs ul {{ margin: 0; padding-left: 1.1em; }}
  .bh-docs li {{ margin: 0 0 2px 0; }}
  .bh-chip {{ display: inline-block; margin: 0 4px 4px 0; padding: 1px 8px; border-radius: 10px;
             border: 1px solid {theme.CYAN}; background: {theme.rgba(theme.CYAN, 0.18)}; white-space: nowrap; }}
  .bh-empty {{ opacity: .45; }}
  .bh-docs a {{ color: inherit; text-decoration-color: {theme.CYAN}; text-underline-offset: 3px; }}
  .bh-nowrap {{ white-space: nowrap; }}
</style>
"""


def _bullets(points: tuple[str, ...]) -> str:
    if not points:
        return EMPTY_CELL
    return "<ul>" + "".join(f"<li>{escape(p)}</li>" for p in points) + "</ul>"


def _doc_link(name: str) -> str:
    url = original_url(name)
    if url is None:
        return escape(name)
    return f'<a href="{escape(url)}" target="_blank" title="Open the original">{escape(name)}</a>'


def documents_html(docs: list[ProcessedDocument]) -> str:
    """Table of processed documents with topics and a Situation/Complication/Solution summary.
    HTML instead of st.dataframe so the bullet points wrap and stay readable."""
    rows = []
    for d in docs:
        chips = "".join(f'<span class="bh-chip">{escape(t)}</span>' for t in d.topics)
        rows.append(
            "<tr>"
            f"<td><b>{_doc_link(d.name)}</b></td>"
            f'<td class="bh-nowrap">{d.date:%Y-%m-%d %H:%M}</td>'
            f"<td>{escape(d.type)}</td>"
            f"<td>{chips or EMPTY_CELL}</td>"
            f"<td>{_bullets(d.situation)}</td>"
            f"<td>{_bullets(d.complication)}</td>"
            f"<td>{_bullets(d.solution)}</td>"
            "</tr>"
        )
    head = "".join(f"<th>{c}</th>" for c in DOC_COLUMNS)
    body = "".join(rows)
    return f'{DOCS_CSS}<table class="bh-docs"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def submit_documents(files: list[tuple[str, bytes]]) -> dict | None:
    """Send files to the API for processing, into the chosen project. If the API cannot be reached, keep them in
    input/confluence and the store (processed later) and return None."""
    try:
        with st.spinner(f"Processing {len(files)} file(s) with the LLM ..."):
            return upload_to_api(files, scope.project_id())
    except API_ERRORS as exc:
        if reason := error_detail(exc):
            st.error(f"Not saved: {reason}")
            return None
        try:
            for name, content in files:
                save_input(name, content, scope.project_id())
        except DocumentExists as conflict:
            st.error(f"Not saved: {conflict}")
            return None
        st.warning(
            f"Saved {', '.join(n for n, _ in files)}, but the API at {api_url()} did not answer "
            f"({exc}). Run POST /confluence/process once it is up."
        )
        return None


def upload_section() -> None:
    """Collapsible uploader: files go to the API, which stores and processes them."""
    with st.expander("⬆️ Upload documents", expanded=False):
        files = st.file_uploader(
            "Confluence HTML exports",
            type=[suffix.lstrip(".") for suffix in paths.HTML_SUFFIXES],
            accept_multiple_files=True,
            key=f"uploads-{st.session_state.get('upload_round', 0)}",  # new key = empty widget
        )
        if st.button("Upload and process", type="primary", disabled=not files):
            result = submit_documents([(f.name, f.getvalue()) for f in files])
            if result is None:
                return
            st.session_state["upload_round"] = st.session_state.get("upload_round", 0) + 1
            st.session_state["flash"] = (
                f"Processed {len(result['processed'])} file(s), "
                f"{len(result['findings'])} findings after the new analysis."
            )
            st.rerun()


@st.dialog("Original document", width="large")
def show_original(name: str) -> None:
    """Dialog with the stored original and a download button."""
    path = original_path(name)
    if path is None:
        st.warning("No original stored for this document.")
        return
    content = path.read_bytes()
    st.caption(name)
    st.iframe(content.decode("utf-8", errors="replace"), height=600)
    st.download_button("Download", content, file_name=name)


@st.dialog("Delete document")
def confirm_delete(name: str) -> None:
    """Dialog that asks before a document is deleted."""
    st.write(
        f"Delete **{name}**? The original, its entry in the list and all of its results on "
        "the timeline are removed. This cannot be undone."
    )
    left, right = st.columns(2)
    if left.button("Delete", type="primary", width="stretch"):
        try:
            d = delete_via_api(name)
        except API_ERRORS as exc:
            st.error(f"Not deleted: the API at {api_url()} did not answer ({exc}).")
            return
        st.session_state["flash"] = (
            f"Deleted {d['document']}: {d['items']} results and {d['findings']} findings removed."
        )
        st.rerun()
    if right.button("Cancel", width="stretch"):
        st.rerun()


def documents_page() -> None:
    """The "Documents" view."""
    st.title("Processed documents")
    st.caption(f"Project: {plain(scope.project_name())}. Uploads go to this project.")
    if flash := st.session_state.pop("flash", None):
        st.success(flash)
    upload_section()
    docs = scope.documents()
    if not docs:
        st.info("No documents processed yet.")
        return
    st.html(documents_html(docs))
    for d in docs:
        if d.unread:
            st.warning(
                f"The model could not read about {d.unread} % of {d.name}. Results may be missing. "
                "Split the document or raise LLM_CONTEXT, then upload it again."
            )
    st.caption(f"{len(docs)} documents. Click a name to open the original.")

    st.subheader("Manage a document")
    pick, open_col, delete_col = st.columns([4, 1, 1], vertical_alignment="bottom")
    name = pick.selectbox("Document", [d.name for d in docs], key=scope.key("doc_pick"))
    if open_col.button("Open", width="stretch", disabled=original_path(name) is None):
        show_original(name)
    if delete_col.button("🗑 Delete", width="stretch"):
        confirm_delete(name)
