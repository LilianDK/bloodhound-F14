"""File uploads as multipart/form-data with the standard library (no extra dependency)."""

from __future__ import annotations

import urllib.request
import uuid
from collections.abc import Iterable


def multipart_request(
    url: str, field: str, files: Iterable[tuple[str, bytes, str]]
) -> urllib.request.Request:
    """A POST request with `files` as (name, content, MIME type), all in the form field `field`."""
    boundary = uuid.uuid4().hex
    body = b""
    for name, content, mime in files:
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
            f'filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'
        )
        body += head.encode() + content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
