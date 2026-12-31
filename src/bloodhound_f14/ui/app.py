"""Streamlit entry point: page setup, sidebar and the views."""

from __future__ import annotations

import streamlit as st

from bloodhound_f14.ui.docsi_page import docsi_page
from bloodhound_f14.ui.documents_page import documents_page
from bloodhound_f14.ui.layout import apply_theme, banner, intro, sidebar
from bloodhound_f14.ui.meeting_page import meeting_page
from bloodhound_f14.ui.projects_page import projects_page
from bloodhound_f14.ui.timeline_page import timeline_page

VIEWS = {
    "Timeline": timeline_page,
    "New meeting": meeting_page,
    "Documents": documents_page,
    "Send to docsi": docsi_page,
    "Projects": projects_page,
}


def main() -> None:
    """Render one page: sidebar, header and the chosen view."""
    st.set_page_config(page_title="bloodhound", page_icon="🐕", layout="wide")
    view = sidebar(list(VIEWS))
    apply_theme()
    banner()
    intro()
    VIEWS[view]()


main()
