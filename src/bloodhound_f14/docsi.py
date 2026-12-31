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
from bloodhound_f14.projects import project_of
from bloodhound_f14.transfers import (
    DocsiProject,
    Transfer,
    load_docsi_projects,
    record_transfers,
    save_docsi_projects,
)

# Action items stay in bloodhound: they do not belong in documentation.
SENDABLE_TERMS = ("decision", "requirement", "assumption", "issue", "risk")
PRESELECTED_TERMS = ("decision", "requirement")
TIMEOUT = 15.0  # seconds
MAX_RESULTS = 200  # docsi accepts this many per request, and texts up to these lengths:
MAX_TITLE, MAX_TEXT, MAX_WARNING = 300, 4000, 1000


class DocsiError(Exception):
    """docsi did not accept a request; the message is meant for the user."""


@dataclass(frozen=True)
class SendOutcome:
    """What `send` did. If not `sent`, the results are recorded as not transferred yet."""

    sent: bool  # docsi accepted the results
    count: int  # number of results
    error: str = ""  # why docsi did not accept them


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
            # docsi expects X-Docsi on every request that writes, in addition to the key.
            headers={"Authorization": f"Bearer {cfg.docsi_api_key}", "X-Docsi": "1"},
            timeout=TIMEOUT,
        )
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeEncodeError) as exc:
        raise DocsiError(f"docsi is not reachable ({type(exc).__name__})") from exc
    if response.status_code in (401, 403):
        raise DocsiError("docsi refused the key (missing, blocked or not valid for this project)")
    if response.status_code == 404:
        raise DocsiError("docsi does not accept results for this project with this key")
    if not response.is_success:
        raise DocsiError(f"docsi answered with status {response.status_code}")
    return response


def list_projects() -> tuple[list[DocsiProject], str]:
    """The projects the key may write to. If docsi cannot be asked: the last known ones and
    the reason."""
    try:
        answer = _request("GET", "/api/intake")
        projects = [DocsiProject.from_dict(p) for p in answer.json()["projects"]]
    except DocsiError as exc:
        return load_docsi_projects(), str(exc)
    except (ValueError, KeyError, TypeError):
        return load_docsi_projects(), "docsi sent an answer that bloodhound does not understand"
    save_docsi_projects(projects)
    return projects, ""


def payload(
    meeting: Meeting, items: list[Item], findings: list[Finding], current: list[str]
) -> dict:
    """Body for docsi: the meeting and its chosen results, conflicts added as a warning.
    `current` are the ids of all results the meeting has now: docsi uses it to recognize a
    result that was only worded differently."""
    conflicts = [f for f in findings if f.kind == "inconsistency"]
    return {
        "meeting": {"source": meeting.source, "title": meeting.title[:MAX_TITLE]},
        "items": [
            {
                "id": i.id,
                "term": i.term,
                "text": i.text[:MAX_TEXT],
                "quote": i.quote[:MAX_TEXT],
                "topic": i.topic[:MAX_TITLE],
                "date": i.date.isoformat(),
                "warning": " ".join(f.explanation for f in conflicts if i.id in f.item_ids)[
                    :MAX_WARNING
                ],
            }
            for i in items
        ],
        "current": current,
    }


def send(source: str, project_id: str, item_ids: list[str]) -> SendOutcome:
    """Send results of the meeting `source` to a docsi project and record the outcome.
    Sending again is safe, docsi recognizes entries it already has. Raises ValueError if the
    request itself makes no sense."""
    if not configured():
        raise ValueError("docsi is not configured (DOCSI_URL)")
    owner = project_of(source)
    if owner and (owner.docsi is None or owner.docsi.id != project_id):
        raise ValueError(f"{owner.name} is not linked to this docsi project")
    project = next((p for p in load_docsi_projects() if p.id == project_id), None)
    if project is None:
        raise ValueError("Unknown docsi project")
    with DATA_LOCK:
        meeting = next((m for m in load_meetings() if m.source == source), None)
        items = [i for i in load_items() if i.source == source]
        by_id = {i.id: i for i in items if i.term in SENDABLE_TERMS}
        chosen = list(dict.fromkeys(item_ids))
        if meeting is None or not chosen or any(i not in by_id for i in chosen):
            raise ValueError("Choose existing results of one meeting (no action items)")
        if len(chosen) > MAX_RESULTS:
            raise ValueError(f"Choose at most {MAX_RESULTS} results at once")
        body = payload(meeting, [by_id[i] for i in chosen], load_findings(), [i.id for i in items])
        _record(source, project, chosen, sent=False, error="Sending was interrupted")
    try:
        _request("POST", f"/api/intake/{quote(project.id, safe='')}", body)
        error = ""
    except DocsiError as exc:
        error = str(exc)
    with DATA_LOCK:  # the meeting may have been deleted or analyzed again in the meantime
        existing = {i.id for i in load_items() if i.source == source}
        _record(source, project, [i for i in chosen if i in existing], not error, error)
    return SendOutcome(sent=not error, count=len(chosen), error=error)


def _record(
    source: str, project: DocsiProject, item_ids: list[str], sent: bool, error: str
) -> None:
    now = datetime.now().replace(microsecond=0)
    record_transfers(Transfer(i, source, project, sent, now, error) for i in item_ids)
