"""Meetings, the items extracted from them (decision, risk, ...), the findings that link items,
and how they are grouped for the timeline."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Protocol, TypeVar

from bloodhound_f14 import paths
from bloodhound_f14.jsonstore import load_records, save_records
from bloodhound_f14.paths import DEFINITION_TERMS

FINDING_KINDS = ("inconsistency", "duplicate", "relation")
TOPIC_SEP = " ↔ "  # joins the topics of a finding that spans several topics


# ---- records ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class Item:
    """One result of a meeting: a decision, assumption, risk, requirement, action item or issue."""

    term: str  # one of DEFINITION_TERMS
    text: str  # what was decided, required, ...
    date: date  # date of the result, by default the meeting date
    source: str  # document name the item was extracted from
    topic: str = "General"  # topic the result belongs to
    quote: str = ""  # passage of the source document the item was taken from

    def __post_init__(self) -> None:
        if self.term not in DEFINITION_TERMS:
            raise ValueError(f"Unknown term '{self.term}', expected one of {DEFINITION_TERMS}")

    @property
    def id(self) -> str:
        """Stable short id, used to reference items in findings."""
        key = f"{self.source}|{self.term}|{self.text}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]

    def to_dict(self) -> dict[str, str]:
        return {**asdict(self), "date": self.date.isoformat()}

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


@dataclass(frozen=True)
class Meeting:
    """A document classified as meeting documentation. Its items share the same `source`."""

    source: str  # document name, links the meeting to its items
    title: str  # title of the document
    date: date  # date of the meeting
    topics: tuple[str, ...] = ()  # topics the meeting covers

    def to_dict(self) -> dict:
        return {**asdict(self), "date": self.date.isoformat(), "topics": list(self.topics)}

    @classmethod
    def from_dict(cls, d: dict) -> Meeting:
        return cls(d["source"], d["title"], date.fromisoformat(d["date"]), tuple(d["topics"]))


@dataclass(frozen=True)
class Finding:
    """A link between results of different meetings: an inconsistency, a repeated discussion or
    (across topics) a relation. `topic` is one topic, or several joined by TOPIC_SEP."""

    kind: str  # one of FINDING_KINDS
    topic: str  # one topic, or several joined by TOPIC_SEP
    item_ids: tuple[str, ...]  # ids of the linked results
    explanation: str  # written by the LLM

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


# ---- files (default: the files under data/) --------------------------------------------------
def load_items(path: Path | None = None) -> list[Item]:
    """All results from data/items.json."""
    return load_records(path or paths.ITEMS_FILE, Item.from_dict)


def save_items(items: list[Item], path: Path | None = None) -> None:
    """Write all results to data/items.json."""
    save_records(items, path or paths.ITEMS_FILE)


def load_meetings(path: Path | None = None) -> list[Meeting]:
    """All meetings from data/meetings.json."""
    return load_records(path or paths.MEETINGS_FILE, Meeting.from_dict)


def save_meetings(meetings: list[Meeting], path: Path | None = None) -> None:
    """Write all meetings to data/meetings.json."""
    save_records(meetings, path or paths.MEETINGS_FILE)


def load_findings(path: Path | None = None) -> list[Finding]:
    """All findings from data/findings.json."""
    return load_records(path or paths.FINDINGS_FILE, Finding.from_dict)


def save_findings(findings: list[Finding], path: Path | None = None) -> None:
    """Write all findings to data/findings.json."""
    save_records(findings, path or paths.FINDINGS_FILE)


# ---- grouping --------------------------------------------------------------------------------
def all_topics(items: list[Item]) -> list[str]:
    """Topics ordered by number of items, then name."""
    counts = Counter(item.topic for item in items)
    return sorted(counts, key=lambda t: (-counts[t], t))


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
    grouped: Timeline[T] = defaultdict(lambda: defaultdict(list))
    for item in sorted(items, key=lambda i: i.date, reverse=newest_first):
        iso = item.date.isocalendar()
        grouped[(item.date.year, item.date.month)][(iso.year, iso.week)].append(item)
    return {
        month: dict(sorted(weeks.items(), reverse=newest_first))
        for month, weeks in sorted(grouped.items(), reverse=newest_first)
    }
