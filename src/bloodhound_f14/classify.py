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

Texts that do not fit the model at once are read in overlapping parts (bloodhound_f14.reading).
What the model could not read is reported in `Classification.unread`, never dropped silently.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Container, Iterator
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations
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
from bloodhound_f14.reading import (
    MIN_PART_CHARS,
    PART_CHARS,
    answer_tokens,
    language_of,
    merge_items,
    merge_topics,
    room,
    split_text,
)
from bloodhound_f14.schemas import (
    FINDINGS_SCHEMA,
    ITEMS_SCHEMA,
    MAX_SCS_POINTS,
    MEETING_SCHEMA,
    SCS_SCHEMA,
    TOPICS_SCHEMA,
)
from bloodhound_f14.tracing import generation

logger = logging.getLogger(__name__)

SINGLE_TOPIC_KINDS = ("inconsistency", "duplicate")  # a relation always spans several topics


class NotRead(ValueError):
    """The model read only part of the prompt, or its answer broke off."""


class ChatClient(Protocol):
    """The part of `ollama.Client` the classifier uses (lets tests pass a fake)."""

    def chat(self, model: str, messages: list[dict[str, str]], *, format: Any, options: Any): ...


@dataclass(frozen=True)
class Classification:
    """Everything the LLM found in one document."""

    topics: list[str]  # topics the text covers
    is_meeting_documentation: bool  # whether the text documents a meeting
    confidence: float  # how sure the LLM is about that, 0 to 1
    reason: str  # why the LLM decided so
    meeting_date: date | None = None  # date of the meeting, if found
    items: list[Item] = field(default_factory=list)  # results found in meeting documentation
    situation: list[str] = field(default_factory=list)  # summary, bullet points on the situation
    complication: list[str] = field(
        default_factory=list
    )  # summary, bullet points on the complication
    solution: list[str] = field(default_factory=list)  # summary, bullet points on the solution
    unread: int = 0  # percent of the text the model could not read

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
            "unread": self.unread,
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


def _scs(answer: dict[str, Any]) -> dict[str, list[str]]:
    return {part: _non_empty(answer.get(part, []), MAX_SCS_POINTS) for part in SCS_PARTS}


def _part_note(number: int, total: int, meeting_date: date | None) -> str:
    """What the model has to know if it sees only a part of the document."""
    if total == 1:
        return ""
    when = f" The meeting took place on {meeting_date.isoformat()}." if meeting_date else ""
    return f"This is part {number} of {total} of the documentation.{when}"


def _links(
    answer: dict[str, Any], kinds: Container[str], known_ids: Container[str]
) -> Iterator[tuple[str, tuple[str, ...], str]]:
    """The usable findings of an answer as (kind, item ids, explanation). Unknown kinds and ids
    are dropped, and a finding has to connect at least two results."""
    for f in answer.get("findings", []):
        ids = tuple(dict.fromkeys(i for i in f.get("item_ids", []) if i in known_ids))
        if f.get("kind") in kinds and len(ids) >= 2:
            yield f["kind"], ids, f.get("explanation", "").strip()


def _was_cut(response: Any, prompt: str, context: int) -> bool:
    """Whether the server dropped the end of the prompt or stopped in the middle of the answer."""
    if getattr(response, "done_reason", None) == "length":
        return True
    tokens = getattr(response, "prompt_eval_count", None)
    if not isinstance(tokens, int) or tokens <= 0:
        return False  # the server does not say
    # The second check finds a server with a smaller context than LLM_CONTEXT says.
    return tokens >= context * 0.95 or (tokens > 1_000 and len(prompt) > tokens * 7)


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
        self.context = settings().llm_context

    def _language(self, text: str) -> str:
        return settings().result_language or language_of(text)

    def _prompt(self, step: str, **variables: str) -> str:
        return render_prompt(step, self.prompt_dir, self.definitions_dir, **variables)

    def _ask(self, step: str, schema: dict[str, Any], **variables: str) -> dict[str, Any]:
        """Render prompt/<step>.md with `variables`, send it and return the parsed answer. Raises
        `NotRead` if the model did not get all of it or could not finish."""
        prompt = self._prompt(step, **variables)
        with generation(step, self.model):
            response = self.client.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                format=schema,
                options={
                    "temperature": 0,
                    "num_ctx": self.context,
                    "num_predict": answer_tokens(self.context),
                },
            )
            if _was_cut(response, prompt, self.context):
                raise NotRead(f"{step}: too long for the model")
            try:
                return json.loads(response.message.content)
            except json.JSONDecodeError as exc:
                raise NotRead(f"{step}: no usable answer") from exc

    def _parts(self, step: str, text: str, **variables: str) -> list[str]:
        """The text in parts that fit next to the prompt of this step."""
        size = room(self.context, len(self._prompt(step, input="", **variables)))
        return split_text(text, min(size, PART_CHARS))

    def _read(
        self, step: str, schema: dict[str, Any], text: str, **variables: str
    ) -> tuple[list[tuple[str, dict[str, Any]]], int]:
        """Ask about one part: (part, answer) pairs and the number of characters not read. A part
        that is too long after all is halved and asked again."""
        try:
            return [(text, self._ask(step, schema, input=text, **variables))], 0
        except NotRead:
            if len(text) <= MIN_PART_CHARS:
                return [], len(text)
        answers, unread = [], 0
        for half in split_text(text, len(text) * 5 // 8):
            more, missing = self._read(step, schema, half, **variables)
            answers += more
            unread += missing
        return answers, min(unread, len(text))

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
        verdict = self._verdict(text, topics)
        is_meeting = bool(verdict["is_meeting_documentation"])
        meeting_date, items, unread = (
            self.extract_items(text, source, fallback_date, topics) if is_meeting else (None, [], 0)
        )
        summary, not_summarized = self.summarize_scs(text, topics)
        if not is_meeting:
            unread = not_summarized
        return Classification(
            topics=topics,
            is_meeting_documentation=is_meeting,
            confidence=float(verdict["confidence"]),
            reason=verdict["reason"],
            meeting_date=meeting_date,
            items=items,
            unread=min(100, math.ceil(100 * unread / max(len(text), 1))),
            **summary,
        )

    def topics(self, text: str, known_topics: list[str] | None = None) -> list[str]:
        """Step 1: up to `max_topics` topics; existing topic names are reused where they fit."""
        known = list(known_topics or [])
        found: list[list[str]] = []
        fixed = {"max_topics": str(self.max_topics), "language": self._language(text)}
        for part in self._parts("classify_topics", text, known_topics=", ".join(known), **fixed):
            answers, _ = self._read(
                "classify_topics",
                TOPICS_SCHEMA,
                part,
                known_topics=", ".join(known) or "none yet",
                **fixed,
            )
            for _, answer in answers:
                found.append(_non_empty(answer["topics"], self.max_topics))
                known += [t for t in found[-1] if t not in known]
        return merge_topics(found, self.max_topics)

    def _verdict(self, text: str, topics: list[str]) -> dict[str, Any]:
        """Step 2: the signs of meeting documentation (date, attendees, agenda) stand at the
        beginning, so the first part is enough."""
        names = ", ".join(topics) or "none"
        first = self._parts("classify_meeting", text, topics=names)[0]
        answers, _ = self._read("classify_meeting", MEETING_SCHEMA, first, topics=names)
        if not answers:
            raise NotRead("The model gave no usable answer. Check LLM_MODEL and LLM_CONTEXT.")
        return answers[0][1]

    def extract_items(
        self,
        text: str,
        source: str = "",
        fallback_date: date | None = None,
        topics: list[str] | None = None,
    ) -> tuple[date | None, list[Item], int]:
        """Step 3: extract items from meeting documentation: (meeting date, items, characters not
        read). Items without a date get the meeting date, or `fallback_date` (default: today) if
        the meeting date is unknown. Each item is assigned to one of `topics`; unknown topic names
        fall back to the first topic."""
        topics = topics or ["General"]
        fixed = {"topics": ", ".join(topics), "language": self._language(text)}
        parts = self._parts("extract_items", text, part=" " * 200, **fixed)
        meeting_date, answers, unread = None, [], 0
        for number, part in enumerate(parts, 1):
            note = _part_note(number, len(parts), meeting_date)
            more, missing = self._read("extract_items", ITEMS_SCHEMA, part, part=note, **fixed)
            for _, answer in more:
                meeting_date = meeting_date or _parse_date(answer.get("meeting_date"))
            answers += more
            unread += missing
        default = meeting_date or fallback_date or date.today()
        found = [
            (
                part,
                [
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
                ],
            )
            for part, answer in answers
        ]
        return meeting_date, merge_items(found), unread

    def summarize_scs(
        self, text: str, topics: list[str] | None = None
    ) -> tuple[dict[str, list[str]], int]:
        """Step 4: Situation / Complication / Solution bullet points (empty lists where nothing
        fits) and the number of characters not read. The summaries of several parts are
        summarized again."""
        fixed = {"topics": ", ".join(topics or []) or "none", "language": self._language(text)}
        summaries, unread = [], 0
        for part in self._parts("summarize_scs", text, **fixed):
            answers, missing = self._read("summarize_scs", SCS_SCHEMA, part, **fixed)
            summaries += [_scs(answer) for _, answer in answers]
            unread += missing
        while len(summaries) > 1:
            notes = "\n\n".join(
                "\n".join(f"{part}: {point}" for part in SCS_PARTS for point in summary[part])
                for summary in summaries
            )
            shorter = []
            for part in self._parts("summarize_scs", notes, **fixed):
                answers, _ = self._read("summarize_scs", SCS_SCHEMA, part, **fixed)
                shorter += [_scs(answer) for _, answer in answers]
            if not shorter or len(shorter) >= len(summaries):
                break  # the model cannot make it shorter
            summaries = shorter
        empty: dict[str, list[str]] = {part: [] for part in SCS_PARTS}
        return (summaries[0] if summaries else empty), unread

    # ---- all documents (steps 5-6) -----------------------------------------------------------
    def analyze(self, items: list[Item], meetings: list[Meeting]) -> list[Finding]:
        """Run analyze_topic for every topic, then look for relations across topics."""
        topics = sorted({i.topic for i in items})
        findings = [f for t in topics for f in self.analyze_topic(t, items, meetings)]
        return findings + self.analyze_relations(items, meetings)

    def _compare(self, step: str, lines: list[str], **variables: str) -> dict[str, Any]:
        """Ask for findings among the lines. More than fit at once are split into blocks, and
        every two blocks are read together, so each line still meets every other."""
        variables["language"] = self._language("\n".join(x.split(" | ", 3)[-1] for x in lines))
        size = room(self.context, len(self._prompt(step, items="", **variables)))
        blocks: list[list[str]] = [[]]
        fits = sum(len(line) + 1 for line in lines) <= size
        for line in lines:
            if not fits and blocks[-1] and sum(map(len, blocks[-1])) + len(line) > size * 0.45:
                blocks.append([])
            blocks[-1].append(line)
        pairs = [blocks] if len(blocks) == 1 else list(combinations(blocks, 2))
        findings: dict[tuple, dict[str, Any]] = {}
        for pair in pairs:
            items = "\n".join(line for block in pair for line in block)
            try:
                answer = self._ask(step, FINDINGS_SCHEMA, items=items, **variables)
            except NotRead as exc:  # keep the findings of the other blocks
                logger.warning("Results not compared: %s", exc)
                continue
            for f in answer.get("findings", []):
                key = (f.get("kind"), tuple(sorted(f.get("item_ids", []))))
                findings.setdefault(key, f)
        return {"findings": list(findings.values())}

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
        answer = self._compare("analyze_topic", lines, topic=topic)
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
        answer = self._compare("analyze_relations", lines)
        topic_of = {i.id: i.topic for i in items}
        findings = []
        for kind, ids, explanation in _links(answer, FINDING_KINDS, topic_of):
            topics = sorted({topic_of[i] for i in ids})
            if len(topics) >= 2:
                findings.append(Finding(kind, TOPIC_SEP.join(topics), ids, explanation))
        return findings
