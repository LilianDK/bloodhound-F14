"""Meetings, the items extracted from them (decision, risk, ...) and the timeline grouping."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Protocol, TypeVar

from bloodhound_f14.paths import DEFINITION_TERMS, FINDINGS_FILE, ITEMS_FILE, MEETINGS_FILE


@dataclass(frozen=True)
class Item:
    """One result of a meeting: a decision, assumption, risk, requirement, action item or issue."""

    term: str  # one of DEFINITION_TERMS
    text: str
    date: date
    source: str  # document name the item was extracted from
    topic: str = "General"
    quote: str = ""  # passage of the source document the item was taken from

    @property
    def id(self) -> str:
        """Stable short id, used to reference items in findings."""
        key = f"{self.source}|{self.term}|{self.text}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]

    def __post_init__(self) -> None:
        if self.term not in DEFINITION_TERMS:
            raise ValueError(f"Unknown term '{self.term}', expected one of {DEFINITION_TERMS}")

    def to_dict(self) -> dict[str, str]:
        d = asdict(self)
        d["date"] = self.date.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: dict[str, str]) -> Item:
        return cls(
            term=d["term"],
            text=d["text"],
            date=date.fromisoformat(d["date"]),
            source=d["source"],
            topic=d.get("topic", "General"),
            quote=d.get("quote", ""),
        )


def load_items(path: Path = ITEMS_FILE) -> list[Item]:
    """All results from data/items.json."""
    if not path.is_file():
        return []
    return [Item.from_dict(i) for i in json.loads(path.read_text(encoding="utf-8"))]


def save_items(items: list[Item], path: Path = ITEMS_FILE) -> None:
    """Write all results to data/items.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([i.to_dict() for i in items], indent=2, ensure_ascii=False), encoding="utf-8"
    )


@dataclass(frozen=True)
class Meeting:
    """A document classified as meeting documentation. Its items share the same `source`."""

    source: str  # document name, links the meeting to its items
    title: str
    date: date
    topics: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {**asdict(self), "date": self.date.isoformat(), "topics": list(self.topics)}

    @classmethod
    def from_dict(cls, d: dict) -> Meeting:
        return cls(d["source"], d["title"], date.fromisoformat(d["date"]), tuple(d["topics"]))


def load_meetings(path: Path = MEETINGS_FILE) -> list[Meeting]:
    """All meetings from data/meetings.json."""
    if not path.is_file():
        return []
    return [Meeting.from_dict(m) for m in json.loads(path.read_text(encoding="utf-8"))]


def save_meetings(meetings: list[Meeting], path: Path = MEETINGS_FILE) -> None:
    """Write all meetings to data/meetings.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([m.to_dict() for m in meetings], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def items_by_meeting(items: list[Item]) -> dict[str, dict[str, list[Item]]]:
    """source -> term -> items, terms in DEFINITION_TERMS order (the knowledge tree)."""
    tree: dict[str, dict[str, list[Item]]] = {}
    for item in items:
        tree.setdefault(item.source, {t: [] for t in DEFINITION_TERMS})[item.term].append(item)
    return {src: {t: v for t, v in terms.items() if v} for src, terms in tree.items()}


class _Dated(Protocol):
    @property
    def date(self) -> date: ...


T = TypeVar("T", bound=_Dated)

# (year, month) -> (iso_year, iso_week) -> entries
Timeline = dict[tuple[int, int], dict[tuple[int, int], list[T]]]


def build_timeline(items: list[T], newest_first: bool = True) -> Timeline[T]:
    """Group dated entries (items or meetings) by month/year, then by ISO calendar week."""
    grouped: dict[tuple[int, int], dict[tuple[int, int], list[T]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for item in sorted(items, key=lambda i: i.date, reverse=newest_first):
        iso = item.date.isocalendar()
        grouped[(item.date.year, item.date.month)][(iso[0], iso[1])].append(item)
    return {
        month: dict(sorted(weeks.items(), reverse=newest_first))
        for month, weeks in sorted(grouped.items(), reverse=newest_first)
    }


FINDING_KINDS = ("inconsistency", "duplicate", "relation")
TOPIC_SEP = " ↔ "  # joins the topics of a finding that spans several topics


@dataclass(frozen=True)
class Finding:
    """A link between results of different meetings: an inconsistency, a repeated discussion or
    (across topics) a relation. `topic` is one topic, or several joined by TOPIC_SEP."""

    kind: str  # one of FINDING_KINDS
    topic: str
    item_ids: tuple[str, ...]
    explanation: str

    @property
    def topics(self) -> tuple[str, ...]:
        """The topic(s) this finding belongs to."""
        return tuple(self.topic.split(TOPIC_SEP))

    @property
    def cross_topic(self) -> bool:
        """True if the finding links results of different topics."""
        return len(self.topics) > 1

    def to_dict(self) -> dict:
        return {**asdict(self), "item_ids": list(self.item_ids)}

    @classmethod
    def from_dict(cls, d: dict) -> Finding:
        return cls(d["kind"], d["topic"], tuple(d["item_ids"]), d["explanation"])


def load_findings(path: Path = FINDINGS_FILE) -> list[Finding]:
    """All findings from data/findings.json."""
    if not path.is_file():
        return []
    return [Finding.from_dict(f) for f in json.loads(path.read_text(encoding="utf-8"))]


def save_findings(findings: list[Finding], path: Path = FINDINGS_FILE) -> None:
    """Write all findings to data/findings.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([f.to_dict() for f in findings], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def topic_lineage(
    topic: str, items: list[Item], meetings: list[Meeting]
) -> list[tuple[Meeting, list[Item]]]:
    """The meetings that discussed `topic`, oldest first, each with its items for the topic."""
    by_source = {m.source: m for m in meetings}
    grouped: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        if item.topic == topic and item.source in by_source:
            grouped[item.source].append(item)
    order = sorted(grouped, key=lambda src: (by_source[src].date, src))
    return [(by_source[src], grouped[src]) for src in order]


def all_topics(items: list[Item]) -> list[str]:
    """Topics ordered by number of items, then name."""
    counts: dict[str, int] = defaultdict(int)
    for item in items:
        counts[item.topic] += 1
    return sorted(counts, key=lambda t: (-counts[t], t))
