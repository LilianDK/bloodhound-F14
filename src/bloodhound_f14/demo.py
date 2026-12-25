"""Write sample meetings, results and findings to data/ so the UI can be tried without an LLM.

The sample project itself is in demo_data.py.

Run with:  bloodhound-f14-demo
"""

from __future__ import annotations

from datetime import datetime, time
from html import escape

from bloodhound_f14 import paths
from bloodhound_f14.demo_data import FINDINGS, ITEMS, MEETINGS, SUMMARIES
from bloodhound_f14.documents import record_processed
from bloodhound_f14.items import Meeting, save_findings, save_items, save_meetings
from bloodhound_f14.projects import assign_documents, create_project
from bloodhound_f14.protocol import page_html
from bloodhound_f14.store import store_original

SECTION_TITLES = {
    "decision": "Decisions",
    "assumption": "Assumptions",
    "risk": "Risks",
    "requirement": "Requirements",
    "action_item": "Action items",
    "issue": "Open issues",
}


def minutes_html(meeting: Meeting) -> str:
    """A Confluence-like export of the meeting minutes, built from the quoted passages."""
    items = [i for i in ITEMS if i.source == meeting.source]
    summary = SUMMARIES[meeting.source]
    sections = []
    for term, title in SECTION_TITLES.items():
        quotes = [i.quote or i.text for i in items if i.term == term]
        if quotes:
            sections.append(
                f"<h2>{title}</h2><ul>" + "".join(f"<li>{escape(q)}</li>" for q in quotes) + "</ul>"
            )
    context = " ".join(summary["situation"] + summary["complication"])
    body = (
        f"<h1>{escape(meeting.title)} - {meeting.date:%Y-%m-%d}</h1>"
        f"<p class='meta'>Topics: {escape(', '.join(meeting.topics))}</p>"
        f"<h2>Context</h2><p>{escape(context)}</p>" + "".join(sections)
    )
    return page_html(meeting.title, body, extra_css=".meta{color:#6B778C}")


DEMO_PROJECT = "Customer portal"
API_REFERENCE = "api-reference.html"  # a document that is not a meeting
API_REFERENCE_HTML = (
    "<!DOCTYPE html><html><head><meta charset='utf-8'><title>API reference</title></head><body>"
    "<div id='main-content'><h1>Public REST API</h1><p>Reference documentation of the public "
    "REST API: authentication, endpoints and error codes.</p></div></body></html>"
)


def seed_demo() -> None:
    """`bloodhound-f14-demo`: write the sample data and their originals to data/."""
    save_meetings(MEETINGS)
    save_items(ITEMS)
    save_findings(FINDINGS)
    paths.PROCESSED_FILE.unlink(missing_ok=True)
    paths.PROJECTS_FILE.unlink(missing_ok=True)
    for m in MEETINGS:
        when = datetime.combine(m.date, time(18))
        record_processed(m.source, "meeting", when, topics=m.topics, **SUMMARIES[m.source])
        store_original(m.source, minutes_html(m).encode("utf-8"))
    record_processed(
        API_REFERENCE,
        "other",
        datetime(2026, 11, 18, 9),
        topics=("API", "Documentation"),
        **SUMMARIES[API_REFERENCE],
    )
    store_original(API_REFERENCE, API_REFERENCE_HTML.encode("utf-8"))
    project = create_project(DEMO_PROJECT)
    assign_documents([*(m.source for m in MEETINGS), API_REFERENCE], project.id)
    print(f"Demo data written to {paths.DATA_DIR}")


if __name__ == "__main__":
    seed_demo()
