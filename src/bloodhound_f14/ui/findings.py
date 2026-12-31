"""Tables of findings below the timeline (and after saving a new protocol)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bloodhound_f14.items import Finding, Item, Meeting
from bloodhound_f14.timeline_palette import TERM_LABELS
from bloodhound_f14.ui.language import t

COLUMNS = ("Meeting date", "Meeting", "Topic", "Type", "Text")


def _column_config() -> dict:
    """Identical fixed widths, so that the columns line up across all finding tables."""
    return {
        "Meeting date": st.column_config.DateColumn(
            t("Meeting date"), width=110, format="YYYY-MM-DD"
        ),
        "Meeting": st.column_config.TextColumn(t("Meeting"), width=220),
        "Topic": st.column_config.TextColumn(t("Topic"), width=110),
        "Type": st.column_config.TextColumn(t("Type"), width=110),
        "Text": st.column_config.TextColumn(t("Text"), width=540),
    }


def results_table(item_ids: list[str], items: list[Item], meetings: list[Meeting]) -> pd.DataFrame:
    """One row per result (in the given order) with its meeting."""
    by_id = {i.id: i for i in items}
    by_source = {m.source: m for m in meetings}
    rows = []
    for i in (by_id[x] for x in dict.fromkeys(item_ids) if x in by_id):
        m = by_source.get(i.source)
        rows.append(
            {
                "Meeting date": m.date if m else i.date,
                "Meeting": m.title if m else i.source,
                "Topic": i.topic,
                "Type": t(TERM_LABELS[i.term]),
                "Text": i.text,
            }
        )
    return pd.DataFrame(rows, columns=list(COLUMNS))


def show_results(item_ids: list[str], items: list[Item], meetings: list[Meeting]) -> None:
    """Table of the given results with their meetings."""
    st.dataframe(
        results_table(item_ids, items, meetings),
        hide_index=True,
        width="stretch",
        column_config=_column_config(),
    )


def _finding_block(f: Finding, items: list[Item], meetings: list[Meeting]) -> None:
    st.markdown(f"**{f.topic}:** {f.explanation}")
    show_results(list(f.item_ids), items, meetings)


def show_findings(findings: list[Finding], items: list[Item], meetings: list[Meeting]) -> None:
    """Conflicts first and prominent, then relations between topics (open) and repeated
    discussions (collapsed). Each finding shows the LLM's explanation and its results."""
    conflicts = [f for f in findings if f.kind == "inconsistency"]
    relations = [f for f in findings if f.kind == "relation"]
    repeats = [f for f in findings if f.kind == "duplicate"]

    if conflicts:
        st.error(t("**{n} inconsistencies found**", n=len(conflicts)), icon="🚨")
        for f in conflicts:
            with st.container(border=True):
                _finding_block(f, items, meetings)
    else:
        st.success(t("No inconsistencies found."))

    if relations:
        with st.expander(t("🔗 {n} relations between topics", n=len(relations)), expanded=True):
            for f in relations:
                _finding_block(f, items, meetings)

    if repeats:
        with st.expander(t("{n} repeated discussions", n=len(repeats))):
            for f in repeats:
                _finding_block(f, items, meetings)


def plain(text: str) -> str:
    """Text from documents, the LLM or docsi: show it as it is, not as Markdown."""
    text = " ".join(text.split())
    return "".join(f"\\{c}" if c in r"\`*_{}[]()<>#+-.!|~$:&" else c for c in text)
