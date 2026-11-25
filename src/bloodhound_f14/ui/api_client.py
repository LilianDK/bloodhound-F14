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
import uuid
from urllib.parse import quote

from bloodhound_f14.config import settings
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


def upload_to_api(files: list[tuple[str, bytes]], timeout: float = 900) -> dict:
    """POST (name, content) pairs to /documents as multipart form data; the API stores and
    processes them. Returns the API's JSON answer ({"processed": [...], "findings": [...]})."""
    boundary = uuid.uuid4().hex
    body = b""
    for name, content in files:
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="files"; '
            f'filename="{name}"\r\nContent-Type: text/html\r\n\r\n'
        )
        body += head.encode() + content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        f"{api_url()}/documents",
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())
