"""The main use case: how topics evolved over time, and where meetings contradict each other."""

from __future__ import annotations

import streamlit as st

from bloodhound_f14 import paths
from bloodhound_f14.items import all_topics, load_findings, load_items, load_meetings, topic_lineage
from bloodhound_f14.timeline_svg import TERM_LABELS, topics_timeline_html
from bloodhound_f14.ui.api_client import original_url
from bloodhound_f14.ui.findings import show_findings
from bloodhound_f14.ui.layout import is_dark


def timeline_page() -> None:
    """The "Timeline" view: configuration, topic lanes, findings below."""
    st.header("Timeline configuration")
    meetings = load_meetings(paths.MEETINGS_FILE)
    all_items = load_items(paths.ITEMS_FILE)
    findings = load_findings(paths.FINDINGS_FILE)
    if not meetings:
        st.info("No meetings to show.")
        return

    selected = st.pills(
        "Result types",
        options=list(TERM_LABELS),
        selection_mode="multi",
        default=list(TERM_LABELS),
        format_func=TERM_LABELS.get,
        key="result_types",
    )
    items = [i for i in all_items if i.term in (selected or [])]
    topics = all_topics(items)
    if not topics:
        st.caption("No results of the selected types.")
        return

    conflict_topics = {t for f in findings if f.kind == "inconsistency" for t in f.topics}
    chosen = (
        st.pills(
            "Topic selection:",
            options=topics,
            selection_mode="multi",
            default=topics,
            format_func=lambda t: f"🚨 {t}" if t in conflict_topics else t,
            key="topics",
        )
        or []
    )
    # One lane per chosen topic on a shared time axis; months open and close like an accordion.
    lanes = [(t, topic_lineage(t, items, meetings)) for t in topics if t in chosen]
    # A finding across topics is shown as soon as one of its topics is chosen.
    shown = [f for f in findings if set(f.topics) & set(chosen)]
    if lanes:
        sources = {i.source for _, lineage in lanes for _, its in lineage for i in its}
        links = {name: url for name in sources if (url := original_url(name))}
        html, height = topics_timeline_html(lanes, shown, dark=is_dark(), links=links)
        st.iframe(html, height=height)
    else:
        st.caption("Select at least one topic.")

    show_findings(shown, all_items, meetings)
