"""Write a new meeting protocol. On save it is stored like an uploaded document and the LLM
immediately sorts it into topics and result types and checks it against the timeline."""

from __future__ import annotations

from datetime import date

import streamlit as st

from bloodhound_f14.documents import load_processed
from bloodhound_f14.items import load_findings, load_items, load_meetings
from bloodhound_f14.protocol import TEMPLATE, protocol_filename, protocol_html
from bloodhound_f14.ui import scope
from bloodhound_f14.ui.documents_page import submit_documents
from bloodhound_f14.ui.findings import plain, show_findings, show_results
from bloodhound_f14.ui.language import is_german, t


def meeting_page() -> None:
    """The "New meeting" view: protocol form, save, result of the analysis."""
    st.title(t("New meeting protocol"))
    st.caption(
        t(
            "Write the protocol and save it. It is stored like an uploaded document, the LLM sorts "
            "it into topics and result types and checks it against the timeline for conflicts. "
            "It goes to the project: {project}.",
            project=plain(scope.project_name()),
        )
    )
    st.caption(
        t(
            "Write in English here. The LLM also translates the protocol into German for reading, "
            "see Documents. Switch the language first if you want to write in German."
        )
    )
    if result := st.session_state.pop("protocol_result", None):
        show_protocol_result(result)

    form_round = st.session_state.get("protocol_round", 0)  # new keys = empty form
    with st.form(f"protocol-{form_round}"):
        left, right = st.columns([3, 1])
        title = left.text_input(
            t("Title"), placeholder=t("e.g. Architecture sync"), key=f"title-{form_round}"
        )
        when = right.date_input(
            t("Date"), value=date.today(), format="YYYY-MM-DD", key=f"date-{form_round}"
        )
        participants = st.text_input(
            t("Participants"), placeholder="Anna, Bob, Carla", key=f"participants-{form_round}"
        )
        text = st.text_area(t("Protocol"), value=t(TEMPLATE), height=460, key=f"text-{form_round}")
        saved = st.form_submit_button(t("💾 Save and analyze"), type="primary")
    if not saved:
        return
    if not title.strip():
        st.error(t("Please enter a title."))
        return

    existing = {d.name for d in load_processed()}
    name = protocol_filename(title, when, existing)
    language = "de" if is_german() else "en"
    content = protocol_html(title.strip(), when, participants, text, language).encode("utf-8")
    before = [[f.kind, list(f.item_ids)] for f in load_findings()]
    if submit_documents([(name, content)]) is None:
        return
    st.session_state["protocol_round"] = form_round + 1
    st.session_state["protocol_result"] = {"name": name, "before": before}
    st.rerun()


def show_protocol_result(result: dict) -> None:
    """What the LLM made of the new protocol: its results and the new findings that touch it."""
    name = result["name"]
    items = load_items()
    meetings = load_meetings()
    mine = [i.id for i in items if i.source == name]
    before = {(kind, tuple(ids)) for kind, ids in result["before"]}
    new = [
        f
        for f in load_findings()
        if set(mine) & set(f.item_ids) and (f.kind, f.item_ids) not in before
    ]
    st.success(t("Saved and analyzed **{name}**: {n} results extracted.", name=name, n=len(mine)))
    if mine:
        show_results(mine, items, meetings)
    if new:
        show_findings(new, items, meetings)
    else:
        st.info(t("No conflicts or repeats with earlier meetings found."))
    st.divider()
