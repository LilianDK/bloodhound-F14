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
from typing import Any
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


def _request_json(
    method: str, path: str, body: dict | None = None, timeout: float = 60, language: str = ""
) -> Any:
    request = urllib.request.Request(
        f"{api_url()}{path}",
        data=None if body is None else json.dumps(body).encode(),
        method=method,
        headers={
            "Content-Type": "application/json",
            **({"X-Language": language} if language else {}),
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def protocol(name: str, language: str) -> dict:
    """A protocol written in the UI: {"source", "blocks", "waiting", "log"}."""
    return _request_json("GET", f"/documents/{quote(name, safe='')}/protocol", language=language)


def delete_via_api(name: str) -> dict:
    """Delete a document. The API does it, so it cannot collide with a running analysis."""
    return _request_json("DELETE", f"/documents/{quote(name, safe='')}")


def error_detail(exc: Exception) -> str | None:
    """The reason if the API refused a request (status 4xx); None if it could not be used."""
    if not isinstance(exc, urllib.error.HTTPError) or not 400 <= exc.code < 500:
        return None
    try:
        return str(json.loads(exc.read())["detail"])
    except (ValueError, KeyError, TypeError):
        return f"status {exc.code}"


def save_project(name: str, docsi_id: str, project_id: str = "") -> dict:
    """Create a project, or change the one with `project_id`."""
    body = {"name": name, "docsi_id": docsi_id}
    if project_id:
        return _request_json("PUT", f"/projects/{quote(project_id, safe='')}", body)
    return _request_json("POST", "/projects", body)


def delete_project(project_id: str) -> dict:
    """Delete a project; its documents stay."""
    return _request_json("DELETE", f"/projects/{quote(project_id, safe='')}")


def assign_documents(documents: list[str], project_id: str) -> list[dict]:
    """Move documents to a project ("" = no project)."""
    return _request_json(
        "POST", "/projects/assign", {"documents": documents, "project_id": project_id}
    )


def analyze_project(project_id: str, timeout: float = 900) -> list[dict]:
    """Look for conflicts, repeats and relations within one project again."""
    return _request_json("POST", f"/analyze?project={quote(project_id, safe='')}", timeout=timeout)


def docsi_status() -> dict:
    """{"configured": bool, "projects": [{"id", "name"}], "error": str}"""
    return _request_json("GET", "/docsi")


def send_to_docsi(source: str, project_id: str, item_ids: list[str]) -> dict:
    """Send results of one meeting to a docsi project: {"sent": bool, "count": int, "error": str}"""
    body = {"source": source, "project_id": project_id, "item_ids": item_ids}
    return _request_json("POST", "/docsi/send", body)


def upload_to_api(
    files: list[tuple[str, bytes]], project_id: str = "", timeout: float = 900
) -> dict:
    """POST (name, content) pairs to /documents as multipart form data; the API stores them in
    the project and processes them. Returns the API's JSON answer ({"processed": [...], "findings": [...]})."""
    uploads = [(name, content, "text/html") for name, content in files]
    url = f"{api_url()}/documents?project={quote(project_id, safe='')}"
    request = multipart_request(url, "files", uploads)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())
