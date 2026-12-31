"""Write a new meeting protocol in the UI: the template, the file name and the HTML that is
stored and processed like a Confluence export."""

from __future__ import annotations

import re
from datetime import date
from html import escape

LANGUAGE_META = "bloodhound-language"  # marks documents written in the UI, with their language
DATE, PARTICIPANTS = "Meeting date: ", "Participants: "

TEMPLATE = """## Agenda
- 

## Discussion
- 

## Decisions
- 

## Assumptions
- 

## Risks
- 

## Requirements
- 

## Action items
- Who does what by when

## Open issues
- 
"""


def protocol_filename(title: str, when: date, existing: set[str] = frozenset()) -> str:
    """e.g. "2026-11-25-architecture-sync.html"; a number is added if the name is taken."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "meeting"
    base = f"{when:%Y-%m-%d}-{slug[:60]}"
    name, n = f"{base}.html", 2
    while name in existing:
        name, n = f"{base}-{n}.html", n + 1
    return name


def _body(text: str) -> str:
    """Minimal markdown: "## heading", "- bullet", everything else a paragraph.
    Empty bullets (template placeholders) are left out."""
    out: list[str] = []
    in_list = False
    for raw in text.splitlines():
        line = raw.strip()
        bullet = re.match(r"^[-*]\s*(.*)$", line)
        if in_list and not (bullet and bullet.group(1)):
            out.append("</ul>")
            in_list = False
        if not line or (bullet and not bullet.group(1)):
            continue
        if line.startswith("#"):
            out.append(f"<h2>{escape(line.lstrip('#').strip())}</h2>")
        elif bullet:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{escape(bullet.group(1))}</li>")
        else:
            out.append(f"<p>{escape(line)}</p>")
    if in_list:
        out.append("</ul>")
    # drop headings whose section stayed empty
    html = "".join(out)
    return re.sub(r"<h2>[^<]*</h2>(?=<h2>|$)", "", html)


def page_html(title: str, body: str, extra_css: str = "", language: str = "") -> str:
    """A Confluence-like HTML page with `body` (HTML) as its content in #main-content."""
    meta = f"<meta name='{LANGUAGE_META}' content='{escape(language)}'>" if language else ""
    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'>{meta}<title>{escape(title)}</title>"
        "<style>body{font-family:Arial,sans-serif;max-width:760px;margin:32px auto;"
        "color:#172B4D;background:#FFFFFF;line-height:1.5}h1{font-size:26px}h2{font-size:18px;margin-top:24px}"
        f"{extra_css}</style></head><body><div id='main-content'>{body}</div></body></html>"
    )


def protocol_html(title: str, when: date, participants: str, text: str, language: str = "") -> str:
    """The protocol as an HTML page, ready to be stored and processed. `language` ("de" or "en")
    is the one it was written in."""
    people = f"<p>{PARTICIPANTS}{escape(participants)}</p>" if participants.strip() else ""
    return page_html(
        title,
        f"<h1>{escape(title)} - {when:%Y-%m-%d}</h1>"
        f"<p>{DATE}{when:%Y-%m-%d}</p>{people}{_body(text)}",
        language=language,
    )
