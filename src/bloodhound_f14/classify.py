"""Classify extracted text with a local LLM (Ollama or an OpenAI-compatible local server).

Step 1: topics the text covers.
Step 2: whether the text is meeting documentation.
Step 3 (meeting documentation only): extract decisions, assumptions, risks, requirements,
        action items and issues, each assigned to a topic. The prompt includes the
        definitions from definitions/.
Step 4 (every document): Situation - Complication - Solution summary as bullet points.
Step 5 (across meetings, per topic): find inconsistencies and repeated discussions.

Step 6 (across topics): find relations, conflicts and repeats between different topics.

Every step sends one prompt from prompt/ to the local LLM and asks for JSON that follows a schema,
with temperature 0 so the answers are as reproducible as possible. The model and host come
from LLM_MODEL / LLM_URL (see bloodhound_f14.config).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from bloodhound_f14.config import settings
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
from bloodhound_f14.tracing import generation

MAX_CHARS = 20_000  # keep prompts within typical local context windows

TOPICS_SCHEMA = {
    "type": "object",
    "properties": {"topics": {"type": "array", "items": {"type": "string"}}},
    "required": ["topics"],
}
MEETING_SCHEMA = {
    "type": "object",
    "properties": {
        "is_meeting_documentation": {"type": "boolean"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string"},
    },
    "required": ["is_meeting_documentation", "confidence", "reason"],
}

ITEMS_SCHEMA = {
    "type": "object",
    "properties": {
        "meeting_date": {"type": ["string", "null"]},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(DEFINITION_TERMS)},
                    "text": {"type": "string"},
                    "date": {"type": ["string", "null"]},
                    "topic": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["type", "text", "topic"],
            },
        },
    },
    "required": ["meeting_date", "items"],
}

FINDINGS_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(FINDING_KINDS)},
                    "item_ids": {"type": "array", "items": {"type": "string"}},
                    "explanation": {"type": "string", "minLength": 10},
                },
                "required": ["kind", "item_ids", "explanation"],
            },
        }
    },
    "required": ["findings"],
}

SCS_SCHEMA = {
    "type": "object",
    "properties": {
        part: {"type": "array", "items": {"type": "string"}, "maxItems": 4}
        for part in ("situation", "complication", "solution")
    },
    "required": ["situation", "complication", "solution"],
}


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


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

    def _ask(self, step: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        with generation(step, self.model):
            response = self.client.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                format=schema,
                options={"temperature": 0},
            )
            return json.loads(response.message.content)

    def topics(self, text: str, known_topics: list[str] | None = None) -> list[str]:
        """Step 1: up to `max_topics` topics; existing topic names are reused where they fit."""

        prompt = render_prompt(
            "classify_topics",
            self.prompt_dir,
            self.definitions_dir,
            input=text[:MAX_CHARS],
            max_topics=str(self.max_topics),
            known_topics=", ".join(known_topics or []) or "none yet",
        )
        topics = self._ask("classify_topics", prompt, TOPICS_SCHEMA)["topics"]
        return [t.strip() for t in topics if t.strip()][: self.max_topics]

    def extract_items(
        self,
        text: str,
        source: str = "",
        fallback_date: date | None = None,
        topics: list[str] | None = None,
    ) -> tuple[date | None, list[Item]]:
        """Extract items from meeting documentation. Items without a date get the meeting
        date, or `fallback_date` (default: today) if the meeting date is unknown. Each item is
        assigned to one of `topics`; unknown topic names fall back to the first topic."""
        topics = topics or ["General"]
        prompt = render_prompt(
            "extract_items",
            self.prompt_dir,
            self.definitions_dir,
            input=text[:MAX_CHARS],
            topics=", ".join(topics),
        )
        result = self._ask("extract_items", prompt, ITEMS_SCHEMA)
        meeting_date = _parse_date(result.get("meeting_date"))
        default = meeting_date or fallback_date or date.today()
        items = [
            Item(
                term=i["type"],
                text=i["text"].strip(),
                date=_parse_date(i.get("date")) or default,
                source=source,
                topic=i.get("topic") if i.get("topic") in topics else topics[0],
                quote=(i.get("quote") or "").strip(),
            )
            for i in result.get("items", [])
            if i.get("type") in DEFINITION_TERMS and i.get("text", "").strip()
        ]
        return meeting_date, items

    def classify(
        self,
        text: str,
        source: str = "",
        fallback_date: date | None = None,
        known_topics: list[str] | None = None,
    ) -> Classification:
        """Steps 1-4 for one document: topics, meeting yes/no, results, S/C/S summary."""

        topics = self.topics(text, known_topics)
        prompt = render_prompt(
            "classify_meeting",
            self.prompt_dir,
            input=text[:MAX_CHARS],
            topics=", ".join(topics) or "none",
        )
        result = self._ask("classify_meeting", prompt, MEETING_SCHEMA)
        is_meeting = bool(result["is_meeting_documentation"])
        meeting_date, items = (
            self.extract_items(text, source, fallback_date, topics) if is_meeting else (None, [])
        )
        scs = self.summarize_scs(text, topics)
        return Classification(
            topics=topics,
            is_meeting_documentation=is_meeting,
            confidence=float(result["confidence"]),
            reason=result["reason"],
            meeting_date=meeting_date,
            items=items,
            **scs,
        )

    def summarize_scs(self, text: str, topics: list[str] | None = None) -> dict[str, list[str]]:
        """Situation / Complication / Solution bullet points; empty lists where nothing fits."""
        prompt = render_prompt(
            "summarize_scs",
            self.prompt_dir,
            input=text[:MAX_CHARS],
            topics=", ".join(topics or []) or "none",
        )
        result = self._ask("summarize_scs", prompt, SCS_SCHEMA)
        return {
            part: [b.strip() for b in result.get(part, []) if b.strip()][:4]
            for part in ("situation", "complication", "solution")
        }

    def analyze_topic(
        self, topic: str, items: list[Item], meetings: list[Meeting]
    ) -> list[Finding]:
        """Find inconsistencies and repeated discussions within one topic across meetings."""
        lineage = topic_lineage(topic, items, meetings)
        if len(lineage) < 2:  # needs at least two meetings to compare
            return []
        lines = [
            f"[{i.id}] {m.date:%Y-%m-%d} | {m.title} | {i.term} | {i.text}"
            for m, meeting_items in lineage
            for i in meeting_items
        ]
        prompt = render_prompt(
            "analyze_topic",
            self.prompt_dir,
            self.definitions_dir,
            topic=topic,
            items="\n".join(lines),
        )
        known = {i.id for _, meeting_items in lineage for i in meeting_items}
        findings = []
        for f in self._ask("analyze_topic", prompt, FINDINGS_SCHEMA).get("findings", []):
            ids = tuple(dict.fromkeys(i for i in f.get("item_ids", []) if i in known))
            if f.get("kind") in ("inconsistency", "duplicate") and len(ids) >= 2:
                findings.append(Finding(f["kind"], topic, ids, f.get("explanation", "").strip()))
        return findings

    def analyze_relations(self, items: list[Item], meetings: list[Meeting]) -> list[Finding]:
        """Find links between results of different topics, e.g. a frontend decision that depends
        on a budget decision, or a conflict between them."""
        if len({i.topic for i in items}) < 2:
            return []
        by_source = {m.source: m for m in meetings}
        ordered = sorted(
            items,
            key=lambda i: (by_source[i.source].date if i.source in by_source else i.date, i.id),
        )
        lines = [
            f"[{i.id}] {by_source[i.source].date if i.source in by_source else i.date:%Y-%m-%d}"
            f" | {i.topic} | {i.term} | {i.text}"
            for i in ordered
        ]
        prompt = render_prompt(
            "analyze_relations", self.prompt_dir, self.definitions_dir, items="\n".join(lines)
        )
        by_id = {i.id: i for i in items}
        findings = []
        for f in self._ask("analyze_relations", prompt, FINDINGS_SCHEMA).get("findings", []):
            ids = tuple(dict.fromkeys(i for i in f.get("item_ids", []) if i in by_id))
            topics = sorted({by_id[i].topic for i in ids})
            if f.get("kind") in FINDING_KINDS and len(ids) >= 2 and len(topics) >= 2:
                findings.append(
                    Finding(
                        f["kind"], TOPIC_SEP.join(topics), ids, f.get("explanation", "").strip()
                    )
                )
        return findings

    def analyze(self, items: list[Item], meetings: list[Meeting]) -> list[Finding]:
        """Run analyze_topic for every topic, then look for relations across topics."""
        topics = sorted({i.topic for i in items})
        findings = [f for t in topics for f in self.analyze_topic(t, items, meetings)]
        return findings + self.analyze_relations(items, meetings)
