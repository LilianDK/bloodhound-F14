"""Turn a document into plain text.

Two extractors are available and both return an `ExtractedText`:

* `BuiltinExtractor` (default) parses Confluence HTML exports locally with BeautifulSoup.
* `HttpExtractor` sends the file to an external extractor service. Use it to plug in another
  service (e.g. one that also reads PDF or Word) by setting one environment variable:

      BLOODHOUND_EXTRACTOR_URL=http://my-extractor:9000/extract

  The service must accept `POST <url>` with the file as multipart form field `file` and answer
  with JSON that contains at least `"text"` (and optionally `"title"`). The `/extract`
  endpoint of this project's own API follows the same contract, see docs/extractor-service.md.

`get_extractor()` picks the right one from the configuration.
"""

from __future__ import annotations

import json
import mimetypes
import re
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from bs4 import BeautifulSoup

from bloodhound_f14.config import settings

# Confluence exports wrap the page body in one of these; fall back to <body>.
_CONTENT_SELECTORS = ("#main-content", ".wiki-content", "#content", "body")
_DROP_TAGS = ("script", "style", "noscript", "head", "nav", "header", "footer")
_BLOCK_TAGS = ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "table")


@dataclass(frozen=True)
class ExtractedText:
    """Title and plain text of a document."""

    name: str  # file name of the document
    title: str  # page title (falls back to the file name without extension)
    text: str  # plain text, one paragraph per line


def extract_text(html: str, name: str = "") -> ExtractedText:
    """Return the page title and plain text (one paragraph per line) of an HTML page."""
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.find(id="title-text") or soup.find("title") or soup.find("h1")
    title = title_tag.get_text(" ", strip=True) if title_tag else Path(name).stem

    for tag in soup(_DROP_TAGS):
        tag.decompose()
    for tag in soup.find_all(_BLOCK_TAGS):  # keep paragraphs apart
        tag.insert_before("\n")
        tag.insert_after("\n")
    for cell in soup.find_all(("td", "th")):  # table cells become "a | b | c"
        cell.insert_after(" | ")

    root = next((n for sel in _CONTENT_SELECTORS if (n := soup.select_one(sel))), soup)
    raw = root.get_text()
    lines = (re.sub(r"[ \t\xa0]+", " ", line).strip(" |") for line in raw.splitlines())
    text = "\n".join(line for line in lines if line)
    return ExtractedText(name=name, title=title, text=text)


def extract_file(path: Path) -> ExtractedText:
    """Built-in extraction of an HTML file."""
    return extract_text(path.read_text(encoding="utf-8", errors="replace"), path.name)


class Extractor(Protocol):
    """Anything that turns a file into text."""

    def __call__(self, path: Path) -> ExtractedText: ...


class BuiltinExtractor:
    """Local HTML extraction, no service needed."""

    def __call__(self, path: Path) -> ExtractedText:
        return extract_file(path)


class HttpExtractor:
    """Delegates extraction to an external service (see module docstring for the contract)."""

    def __init__(self, url: str, timeout: float = 120) -> None:
        self.url = url
        self.timeout = timeout

    def __call__(self, path: Path) -> ExtractedText:
        boundary = uuid.uuid4().hex
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="{path.name}"\r\nContent-Type: {mime}\r\n\r\n'
            ).encode()
            + path.read_bytes()
            + f"\r\n--{boundary}--\r\n".encode()
        )
        request = urllib.request.Request(
            self.url,
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            answer = json.loads(response.read())
        if "text" not in answer:
            raise ValueError(f"Extractor at {self.url} answered without a 'text' field")
        return ExtractedText(
            name=path.name, title=answer.get("title") or path.stem, text=answer["text"]
        )


def get_extractor() -> Extractor:
    """The configured extractor: external service if BLOODHOUND_EXTRACTOR_URL is set."""
    url = settings().extractor_url
    return HttpExtractor(url) if url else BuiltinExtractor()
