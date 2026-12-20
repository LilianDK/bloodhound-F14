"""Streamlit UI.

    app.py            entry point: page setup, sidebar, view switch
    layout.py         theme (dark/light, navy/cyan), sidebar with the animated logo and LLM status
    timeline_page.py  "Timeline": configuration, topic lanes on the time axis, findings
    meeting_page.py   "New meeting": write a protocol, save, let the LLM analyze it
    documents_page.py "Documents": list, upload, open original, delete
    findings.py       tables of conflicts, relations and repeats (shared by the pages)
    api_client.py     talks to the FastAPI service (upload, links to originals)

Start with `bloodhound-f14-ui` (or `streamlit run src/bloodhound_f14/ui/app.py`).
Pages only read/write the files under data/ through the domain modules (items, documents,
store); anything that needs the LLM goes through the API.
"""
