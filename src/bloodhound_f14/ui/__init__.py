"""Streamlit UI.

    app.py            entry point: page setup, sidebar, view switch
    layout.py         theme (dark/light, navy/cyan), sidebar with the animated logo
    timeline_page.py  "Timeline": configuration, topic lanes on the time axis, findings
    meeting_page.py   "New meeting": write a protocol, save, let the LLM analyze it
    documents_page.py "Documents": list, upload, open original, delete
    docsi_page.py     "Send to docsi": choose results of a meeting, send, retry
    projects_page.py  "Projects": create, link to docsi, assign documents
    language.py       German and English texts, the button in the sidebar; german.py holds the German ones
    scope.py          the project chosen in the sidebar and its data
    findings.py       tables of conflicts, relations and repeats (shared by the pages)
    api_client.py     talks to the FastAPI service (upload, delete, projects, docsi, links to originals)

Start with `bloodhound-f14-ui` (or `streamlit run src/bloodhound_f14/ui/app.py`).
Pages read the files under data/ through the domain modules (items, documents, store, projects). Every
change goes through the API, so that changes cannot overwrite each other.
"""
