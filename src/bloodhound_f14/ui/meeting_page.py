"""Write a new meeting protocol. On save it is stored like an uploaded document and the LLM
immediately sorts it into topics and result types and checks it against the timeline."""

from __future__ import annotations

from datetime import date

import streamlit as st

from bloodhound_f14 import paths
from bloodhound_f14.documents import load_processed
from bloodhound_f14.items import load_findings, load_items, load_meetings
from bloodhound_f14.protocol import TEMPLATE, protocol_filename, protocol_html
from bloodhound_f14.ui.documents_page import submit_documents
from bloodhound_f14.ui.findings import show_findings, show_results


def meeting_page() -> None:
    """The "New meeting" view: protocol form, save, result of the analysis."""
    st.title("New meeting protocol")
    st.caption(
        "Write the protocol and save it. It is stored like an uploaded document, the LLM sorts "
        "it into topics and result types and checks it against the timeline for conflicts."
    )
    if result := st.session_state.pop("protocol_result", None):
        show_protocol_result(result)

    form_round = st.session_state.get("protocol_round", 0)  # new form key = empty form
    with st.form(f"protocol-{form_round}"):
        left, right = st.columns([3, 1])
        title = left.text_input("Title", placeholder="e.g. Architecture sync")
        when = right.date_input("Date", value=date.today(), format="YYYY-MM-DD")
        participants = st.text_input("Participants", placeholder="Anna, Bob, Carla")
        text = st.text_area("Protocol", value=TEMPLATE, height=460)
        saved = st.form_submit_button("💾 Save and analyze", type="primary")
    if not saved:
        return
    if not title.strip():
        st.error("Please enter a title.")
        return

    existing = {d.name for d in load_processed(paths.PROCESSED_FILE)}
    name = protocol_filename(title, when, existing)
    content = protocol_html(title.strip(), when, participants, text).encode("utf-8")
    before = [[f.kind, list(f.item_ids)] for f in load_findings(paths.FINDINGS_FILE)]
    if submit_documents([(name, content)]) is None:
        return
    st.session_state["protocol_round"] = form_round + 1
    st.session_state["protocol_result"] = {"name": name, "before": before}
    st.rerun()


def show_protocol_result(result: dict) -> None:
    """What the LLM made of the new protocol: its results and the new findings that touch it."""
    name = result["name"]
    items = load_items(paths.ITEMS_FILE)
    meetings = load_meetings(paths.MEETINGS_FILE)
    mine = [i.id for i in items if i.source == name]
    before = {(kind, tuple(ids)) for kind, ids in result["before"]}
    new = [
        f
        for f in load_findings(paths.FINDINGS_FILE)
        if set(mine) & set(f.item_ids) and (f.kind, f.item_ids) not in before
    ]
    st.success(f"Saved and analyzed **{name}**: {len(mine)} results extracted.")
    if mine:
        show_results(mine, items, meetings)
    if new:
        show_findings(new, items, meetings)
    else:
        st.info("No conflicts or repeats with earlier meetings found.")
    st.divider()
