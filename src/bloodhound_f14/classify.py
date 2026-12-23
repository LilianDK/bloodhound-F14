"""Classify extracted text with a local LLM (Ollama or an OpenAI-compatible local server).

Step 1: topics the text covers.
Step 2: whether the text is meeting documentation.
Step 3 (meeting documentation only): extract decisions, assumptions, risks, requirements,
        action items and issues, each assigned to a topic. The prompt includes the
        definitions from definitions/.
Step 4 (every document): Situation - Complication - Solution summary as bullet points.
Step 5 (across meetings, per topic): find inconsistencies and repeated discussions.
Step 6 (across topics): find relations, conflicts and repeats between different topics.

Every step sends one prompt from prompt/ to the local LLM and asks for JSON that follows a schema
(bloodhound_f14.schemas), with temperature 0 so the answers are as reproducible as possible. The
model and host come from LLM_MODEL / LLM_URL (see bloodhound_f14.config).
"""

from __future__ import annotations

import json
from collections.abc import Container, Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from bloodhound_f14.config import settings
from bloodhound_f14.documents import SCS_PARTS
from bloodhound_f14.items import (
    FINDING_KINDS,
    TOPIC_SEP,
    Finding,
    Item,
    Meeting,
    topic_lineage,
)
from bloodhound_f14.llm import llm_client
from bloodhound_f14.paths import DEFINITION_TERMS, DEFINITIONS_DIR, PROMPT_DIR
from bloodhound_f14.prompts import render_prompt
from bloodhound_f14.schemas import (
    FINDINGS_SCHEMA,
    ITEMS_SCHEMA,
    MAX_SCS_POINTS,
    MEETING_SCHEMA,
    SCS_SCHEMA,
    TOPICS_SCHEMA,
)
from bloodhound_f14.tracing import generation

MAX_CHARS = 20_000  # keep prompts within typical local context windows
SINGLE_TOPIC_KINDS = ("inconsistency", "duplicate")  # a relation always spans several topics


class ChatClient(Protocol):
    """The part of `ollama.Client` the classifier uses (lets tests pass a fake)."""

    def chat(self, model: str, messages: list[dict[str, str]], *, format: Any, options: Any): ...


@dataclass(frozen=True)
class Classification:
    """Everything the LLM found in one document."""

    topics: list[str]
    is_meeting_documentation: bool
    confidence: float
    reason: str
    meeting_date: date | None = None
    items: list[Item] = field(default_factory=list)
    situation: list[str] = field(default_factory=list)
    complication: list[str] = field(default_factory=list)
    solution: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        """JSON-ready dict (dates as ISO strings, items as plain dicts)."""
        return {
            "topics": self.topics,
            "is_meeting_documentation": self.is_meeting_documentation,
            "confidence": self.confidence,
            "reason": self.reason,
            "meeting_date": self.meeting_date.isoformat() if self.meeting_date else None,
            "items": [
                {
                    "type": i.term,
                    "text": i.text,
                    "date": i.date.isoformat(),
                    "topic": i.topic,
                    "quote": i.quote,
                }
                for i in self.items
            ],
            "situation": self.situation,
            "complication": self.complication,
            "solution": self.solution,
        }


# ---- reading LLM answers ---------------------------------------------------------------------
def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _non_empty(texts: list[str], limit: int) -> list[str]:
    """Stripped texts without empty ones, at most `limit`."""
    return [t.strip() for t in texts if t.strip()][:limit]


def _links(
    answer: dict[str, Any], kinds: Container[str], known_ids: Container[str]
) -> Iterator[tuple[str, tuple[str, ...], str]]:
    """The usable findings of an answer as (kind, item ids, explanation). Unknown kinds and ids
    are dropped, and a finding has to connect at least two results."""
    for f in answer.get("findings", []):
        ids = tuple(dict.fromkeys(i for i in f.get("item_ids", []) if i in known_ids))
        if f.get("kind") in kinds and len(ids) >= 2:
            yield f["kind"], ids, f.get("explanation", "").strip()


class Classifier:
    """Runs the LLM steps. `client` is a client from `llm_client()` (or a fake with the
    same `chat` method in tests); `model` defaults to LLM_MODEL."""

    def __init__(
        self,
        client: ChatClient | None = None,
        model: str | None = None,
        prompt_dir: Path = PROMPT_DIR,
        definitions_dir: Path = DEFINITIONS_DIR,
        max_topics: int = 5,
    ) -> None:
        self.client = client if client is not None else llm_client()
        self.model = model or settings().llm_model
        self.prompt_dir = prompt_dir
        self.definitions_dir = definitions_dir
        self.max_topics = max_topics

    def _ask(self, step: str, schema: dict[str, Any], **variables: str) -> dict[str, Any]:
        """Render prompt/<step>.md with `variables`, send it and return the parsed answer."""
        prompt = render_prompt(step, self.prompt_dir, self.definitions_dir, **variables)
        with generation(step, self.model):
            response = self.client.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                format=schema,
                options={"temperature": 0},
            )
            return json.loads(response.message.content)

    # ---- one document (steps 1-4) ------------------------------------------------------------
    def classify(
        self,
        text: str,
        source: str = "",
        fallback_date: date | None = None,
        known_topics: list[str] | None = None,
    ) -> Classification:
        """Steps 1-4 for one document: topics, meeting yes/no, results, S/C/S summary."""
        topics = self.topics(text, known_topics)
        verdict = self._ask(
            "classify_meeting",
            MEETING_SCHEMA,
            input=text[:MAX_CHARS],
            topics=", ".join(topics) or "none",
        )
        is_meeting = bool(verdict["is_meeting_documentation"])
        meeting_date, items = (
            self.extract_items(text, source, fallback_date, topics) if is_meeting else (None, [])
        )
        return Classification(
            topics=topics,
            is_meeting_documentation=is_meeting,
            confidence=float(verdict["confidence"]),
            reason=verdict["reason"],
            meeting_date=meeting_date,
            items=items,
            **self.summarize_scs(text, topics),
        )

    def topics(self, text: str, known_topics: list[str] | None = None) -> list[str]:
        """Step 1: up to `max_topics` topics; existing topic names are reused where they fit."""
        answer = self._ask(
            "classify_topics",
            TOPICS_SCHEMA,
            input=text[:MAX_CHARS],
            max_topics=str(self.max_topics),
            known_topics=", ".join(known_topics or []) or "none yet",
        )
        return _non_empty(answer["topics"], self.max_topics)

    def extract_items(
        self,
        text: str,
        source: str = "",
        fallback_date: date | None = None,
        topics: list[str] | None = None,
    ) -> tuple[date | None, list[Item]]:
        """Step 3: extract items from meeting documentation. Items without a date get the meeting
        date, or `fallback_date` (default: today) if the meeting date is unknown. Each item is
        assigned to one of `topics`; unknown topic names fall back to the first topic."""
        topics = topics or ["General"]
        answer = self._ask(
            "extract_items", ITEMS_SCHEMA, input=text[:MAX_CHARS], topics=", ".join(topics)
        )
        meeting_date = _parse_date(answer.get("meeting_date"))
        default = meeting_date or fallback_date or date.today()
        items = [
            Item(
                term=i["type"],
                text=i["text"].strip(),
                date=_parse_date(i.get("date")) or default,
                source=source,
                topic=i["topic"] if i.get("topic") in topics else topics[0],
                quote=(i.get("quote") or "").strip(),
            )
            for i in answer.get("items", [])
            if i.get("type") in DEFINITION_TERMS and i.get("text", "").strip()
        ]
        return meeting_date, items

    def summarize_scs(self, text: str, topics: list[str] | None = None) -> dict[str, list[str]]:
        """Step 4: Situation / Complication / Solution bullet points; empty lists where nothing
        fits."""
        answer = self._ask(
            "summarize_scs",
            SCS_SCHEMA,
            input=text[:MAX_CHARS],
            topics=", ".join(topics or []) or "none",
        )
        return {part: _non_empty(answer.get(part, []), MAX_SCS_POINTS) for part in SCS_PARTS}

    # ---- all documents (steps 5-6) -----------------------------------------------------------
    def analyze(self, items: list[Item], meetings: list[Meeting]) -> list[Finding]:
        """Run analyze_topic for every topic, then look for relations across topics."""
        topics = sorted({i.topic for i in items})
        findings = [f for t in topics for f in self.analyze_topic(t, items, meetings)]
        return findings + self.analyze_relations(items, meetings)

    def analyze_topic(
        self, topic: str, items: list[Item], meetings: list[Meeting]
    ) -> list[Finding]:
        """Step 5: find inconsistencies and repeated discussions within one topic across
        meetings."""
        lineage = topic_lineage(topic, items, meetings)
        if len(lineage) < 2:  # needs at least two meetings to compare
            return []
        lines = [
            f"[{i.id}] {m.date:%Y-%m-%d} | {m.title} | {i.term} | {i.text}"
            for m, meeting_items in lineage
            for i in meeting_items
        ]
        answer = self._ask("analyze_topic", FINDINGS_SCHEMA, topic=topic, items="\n".join(lines))
        known_ids = {i.id for _, meeting_items in lineage for i in meeting_items}
        return [
            Finding(kind, topic, ids, explanation)
            for kind, ids, explanation in _links(answer, SINGLE_TOPIC_KINDS, known_ids)
        ]

    def analyze_relations(self, items: list[Item], meetings: list[Meeting]) -> list[Finding]:
        """Step 6: find links between results of different topics, e.g. a frontend decision that
        depends on a budget decision, or a conflict between them."""
        if len({i.topic for i in items}) < 2:
            return []
        meeting_dates = {m.source: m.date for m in meetings}

        def discussed(item: Item) -> date:
            return meeting_dates.get(item.source, item.date)

        lines = [
            f"[{i.id}] {discussed(i):%Y-%m-%d} | {i.topic} | {i.term} | {i.text}"
            for i in sorted(items, key=lambda i: (discussed(i), i.id))
        ]
        answer = self._ask("analyze_relations", FINDINGS_SCHEMA, items="\n".join(lines))
        topic_of = {i.id: i.topic for i in items}
        findings = []
        for kind, ids, explanation in _links(answer, FINDING_KINDS, topic_of):
            topics = sorted({topic_of[i] for i in ids})
            if len(topics) >= 2:
                findings.append(Finding(kind, TOPIC_SEP.join(topics), ids, explanation))
        return findings
