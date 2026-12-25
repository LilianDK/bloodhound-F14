"""The UI's connection to the FastAPI service.

The API does the heavy lifting (extraction and Ollama). Two URLs are configured, see
bloodhound_f14.config: BLOODHOUND_API_URL is how the UI *server* reaches the API (in Docker:
http://api:8000), BLOODHOUND_API_PUBLIC_URL how the user's *browser* reaches it, used for
links that open original documents in a new tab.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import quote

from bloodhound_f14.config import settings
from bloodhound_f14.multipart import multipart_request
from bloodhound_f14.store import original_path

# Errors that mean "the API could not be used"; callers fall back to saving files only.
API_ERRORS = (urllib.error.URLError, OSError)


def api_url() -> str:
    """Base URL of the API as seen from the UI server."""
    return settings().api_url


def original_url(name: str) -> str | None:
    """Browser link to the stored original of a document, or None if none is stored."""
    if original_path(name) is None:
        return None
    return f"{settings().public_api_url}/documents/{quote(name)}/original"


def _request_json(method: str, path: str, body: dict | None = None, timeout: float = 60) -> dict:
    request = urllib.request.Request(
        f"{api_url()}{path}",
        data=None if body is None else json.dumps(body).encode(),
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def delete_via_api(name: str) -> dict:
    """Delete a document. The API does it, so it cannot collide with a running analysis."""
    return _request_json("DELETE", f"/documents/{quote(name, safe='')}")


def docsi_status() -> dict:
    """{"configured": bool, "projects": [{"id", "name"}], "error": str}"""
    return _request_json("GET", "/docsi")


def send_to_docsi(source: str, project_id: str, item_ids: list[str]) -> dict:
    """Send results of one meeting to a docsi project: {"sent": bool, "count": int, "error": str}"""
    body = {"source": source, "project_id": project_id, "item_ids": item_ids}
    return _request_json("POST", "/docsi/send", body)


def upload_to_api(files: list[tuple[str, bytes]], timeout: float = 900) -> dict:
    """POST (name, content) pairs to /documents as multipart form data; the API stores and
    processes them. Returns the API's JSON answer ({"processed": [...], "findings": [...]})."""
    uploads = [(name, content, "text/html") for name, content in files]
    request = multipart_request(f"{api_url()}/documents", "files", uploads)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())
