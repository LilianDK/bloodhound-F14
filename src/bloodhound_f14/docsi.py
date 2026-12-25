"""Send chosen meeting results to the inbox of a docsi project.

docsi decides what happens with them: a person accepts, changes or rejects each entry there.
Nothing is sent automatically. The HTTP contract is described in docs/docsi.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

import httpx

from bloodhound_f14.config import settings
from bloodhound_f14.items import Finding, Item, Meeting, load_findings, load_items, load_meetings
from bloodhound_f14.jsonstore import DATA_LOCK
from bloodhound_f14.transfers import (
    Project,
    Transfer,
    load_projects,
    record_transfers,
    save_projects,
)

# Action items stay in bloodhound: they do not belong in documentation.
SENDABLE_TERMS = ("decision", "requirement", "assumption", "issue", "risk")
PRESELECTED_TERMS = ("decision", "requirement")
TIMEOUT = 15.0  # seconds
MAX_ITEMS = 200  # results per request, a limit of docsi


class DocsiError(Exception):
    """docsi did not accept a request; the message is meant for the user."""


@dataclass(frozen=True)
class SendOutcome:
    """What `send` did. If not `sent`, the results are recorded as not transferred yet."""

    sent: bool
    count: int
    error: str = ""


def configured() -> bool:
    """True if a docsi server is set."""
    return bool(settings().docsi_url)


def _request(method: str, path: str, body: dict | None = None) -> httpx.Response:
    cfg = settings()
    try:
        # Redirects are not followed: the key must only go to the configured address.
        response = httpx.request(
            method,
            f"{cfg.docsi_url}{path}",
            json=body,
            headers={"Authorization": f"Bearer {cfg.docsi_api_key}", "X-Docsi": "1"},
            timeout=TIMEOUT,
        )
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeEncodeError) as exc:
        raise DocsiError(f"docsi is not reachable ({type(exc).__name__})") from exc
    if response.status_code in (401, 403):
        raise DocsiError("docsi refused the key (missing, blocked or not valid for this project)")
    if not response.is_success:
        raise DocsiError(f"docsi answered with status {response.status_code}")
    return response


def list_projects() -> tuple[list[Project], str]:
    """The projects the key may write to. If docsi cannot be asked: the last known ones and
    the reason."""
    try:
        answer = _request("GET", "/api/intake")
        projects = [Project.from_dict(p) for p in answer.json()["projects"]]
    except DocsiError as exc:
        return load_projects(), str(exc)
    except (ValueError, KeyError, TypeError):
        return load_projects(), "docsi sent an answer that bloodhound does not understand"
    save_projects(projects)
    return projects, ""


def payload(
    meeting: Meeting, items: list[Item], findings: list[Finding], current: list[str]
) -> dict:
    """Body for docsi: the meeting and its results, conflicts as a warning. `current` are the ids
    of all results the meeting has now: docsi tells a new wording from a new result by them."""
    conflicts = [f for f in findings if f.kind == "inconsistency"]
    return {
        "meeting": {
            "source": meeting.source[:300],
            "title": meeting.title[:300],
        },
        "current": current[:2000],
        "items": [
            {
                "id": i.id,
                "term": i.term,
                "text": i.text[:4000],
                "date": i.date.isoformat(),
                "topic": i.topic[:300],
                "quote": i.quote[:4000],
                "warning": " ".join(f.explanation for f in conflicts if i.id in f.item_ids)[:1000],
            }
            for i in items
        ],
    }


def send(source: str, project_id: str, item_ids: list[str]) -> SendOutcome:
    """Send results of the meeting `source` to a docsi project and record the outcome.
    Sending again is safe, docsi recognizes entries it already has. Raises ValueError if the
    request itself makes no sense."""
    if not configured():
        raise ValueError("docsi is not configured (DOCSI_URL)")
    project = next((p for p in load_projects() if p.id == project_id), None)
    if project is None:
        raise ValueError("Unknown docsi project")
    with DATA_LOCK:
        meeting = next((m for m in load_meetings() if m.source == source), None)
        by_id = {i.id: i for i in load_items() if i.source == source and i.term in SENDABLE_TERMS}
        chosen = list(dict.fromkeys(item_ids))
        if meeting is None or not chosen or any(i not in by_id for i in chosen):
            raise ValueError("Choose existing results of one meeting (no action items)")
        findings, current = load_findings(), list(by_id)
        bodies = [
            payload(meeting, [by_id[i] for i in chosen[n : n + MAX_ITEMS]], findings, current)
            for n in range(0, len(chosen), MAX_ITEMS)
        ]
        _record(source, project, chosen, sent=False, error="Sending was interrupted")
    try:
        for body in bodies:
            _request("POST", f"/api/intake/{quote(project.id, safe='')}", body)
        error = ""
    except DocsiError as exc:
        error = str(exc)
    with DATA_LOCK:  # the meeting may have been deleted or analyzed again in the meantime
        existing = {i.id for i in load_items() if i.source == source}
        _record(source, project, [i for i in chosen if i in existing], not error, error)
    return SendOutcome(sent=not error, count=len(chosen), error=error)


def _record(source: str, project: Project, item_ids: list[str], sent: bool, error: str) -> None:
    now = datetime.now().replace(microsecond=0)
    record_transfers(Transfer(i, source, project, sent, now, error) for i in item_ids)
