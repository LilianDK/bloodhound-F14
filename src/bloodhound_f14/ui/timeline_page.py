"""The main use case: how topics evolved over time, and where meetings contradict each other."""

from __future__ import annotations

import streamlit as st

from bloodhound_f14.items import all_topics, topic_lineage
from bloodhound_f14.timeline_palette import TERM_LABELS
from bloodhound_f14.timeline_svg import topics_timeline_html
from bloodhound_f14.ui import scope
from bloodhound_f14.ui.api_client import original_url
from bloodhound_f14.ui.findings import show_findings
from bloodhound_f14.ui.language import t
from bloodhound_f14.ui.layout import is_dark


def timeline_page() -> None:
    """The "Timeline" view: configuration, topic lanes, findings below."""
    st.header(t("Timeline configuration"))
    meetings = scope.meetings()
    all_items = scope.items()
    findings = scope.findings()
    if not meetings:
        st.info(t("No meetings to show."))
        return

    selected = st.pills(
        t("Result types"),
        options=list(TERM_LABELS),
        selection_mode="multi",
        default=list(TERM_LABELS),
        format_func=lambda term: t(TERM_LABELS[term]),
        key="result_types",
    )
    items = [i for i in all_items if i.term in (selected or [])]
    topics = all_topics(items)
    if not topics:
        st.caption(t("No results of the selected types."))
        return

    conflict_topics = {x for f in findings if f.kind == "inconsistency" for x in f.topics}
    chosen = (
        st.pills(
            t("Topic selection:"),
            options=topics,
            selection_mode="multi",
            default=topics,
            format_func=lambda x: f"🚨 {x}" if x in conflict_topics else x,
            key=scope.key("topics"),
        )
        or []
    )
    # One lane per chosen topic on a shared time axis; months open and close like an accordion.
    lanes = [(x, topic_lineage(x, items, meetings)) for x in topics if x in chosen]
    # A finding across topics is shown as soon as one of its topics is chosen.
    shown = [f for f in findings if set(f.topics) & set(chosen)]
    if lanes:
        sources = {i.source for _, lineage in lanes for _, its in lineage for i in its}
        links = {name: url for name in sources if (url := original_url(name))}
        html, height = topics_timeline_html(lanes, shown, dark=is_dark(), links=links, translate=t)
        st.iframe(html, height=height)
    else:
        st.caption(t("Select at least one topic."))

    show_findings(shown, all_items, meetings)
