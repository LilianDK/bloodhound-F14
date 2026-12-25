"""Reading long documents: split them into parts that fit the model, and put the answers together.

A local model reads a limited number of tokens at once (LLM_CONTEXT). A server that gets more
than that drops the rest without an error, so long texts are sent in overlapping parts.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from bloodhound_f14.items import Item

CHARS_PER_TOKEN = 3  # careful estimate: German has 3 to 4, English about 4
PART_CHARS = 8_000  # models overlook results in longer texts, even if they fit
MIN_PART_CHARS = 1_000
OVERLAP_CHARS = 600  # so that a passage at a border is complete in one of the parts

# Frequent words that tell the languages apart
_WORDS = {
    "German": [
        "der",
        "die",
        "das",
        "und",
        "ist",
        "nicht",
        "wir",
        "mit",
        "für",
        "ein",
        "eine",
        "auf",
        "den",
        "von",
        "zu",
        "werden",
        "wird",
        "im",
    ],
    "English": [
        "the",
        "and",
        "is",
        "not",
        "we",
        "with",
        "for",
        "a",
        "an",
        "on",
        "of",
        "to",
        "will",
        "be",
        "in",
        "are",
        "this",
        "that",
    ],
    "French": [
        "le",
        "la",
        "les",
        "et",
        "est",
        "nous",
        "avec",
        "pour",
        "un",
        "une",
        "sur",
        "des",
        "du",
        "sera",
        "dans",
        "que",
        "pas",
    ],
    "Spanish": [
        "el",
        "la",
        "los",
        "y",
        "es",
        "nosotros",
        "con",
        "para",
        "un",
        "una",
        "sobre",
        "del",
        "será",
        "en",
        "que",
        "las",
        "por",
    ],
    "Italian": [
        "il",
        "la",
        "gli",
        "e",
        "è",
        "noi",
        "con",
        "per",
        "un",
        "una",
        "sul",
        "del",
        "sarà",
        "nel",
        "che",
        "non",
        "di",
    ],
}


def answer_tokens(context: int) -> int:
    """How much of the context is kept free for the answer."""
    return context // 3


def room(context: int, prompt_chars: int) -> int:
    """Characters of text that fit next to a prompt of `prompt_chars` and the answer."""
    free = (context - answer_tokens(context)) * CHARS_PER_TOKEN - prompt_chars
    return max(MIN_PART_CHARS, free)


def _pieces(text: str, size: int) -> list[str]:
    """Lines (with their line break), long ones cut after a sentence or a word."""
    pieces = []
    for line in text.splitlines(keepends=True):
        while len(line) > size:
            cut = max(line.rfind(". ", 0, size - 1) + 2, 1)
            if cut < size // 2:
                cut = line.rfind(" ", 0, size) + 1 or size
            pieces.append(line[:cut])
            line = line[cut:]
        pieces.append(line)
    return pieces


def split_text(text: str, size: int, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Parts of at most `size` characters. Each starts with the end of the one before."""
    if len(text) <= size:
        return [text]
    overlap = min(overlap, size // 4)
    pieces = _pieces(text, max(overlap, 1))
    parts, start = [], 0
    while True:
        end, length = start, 0
        while end < len(pieces) and length + len(pieces[end]) <= size:
            length += len(pieces[end])
            end += 1
        parts.append("".join(pieces[start:end]))
        if end == len(pieces):
            return parts
        back, length = end, 0
        while back - 1 > start and length + len(pieces[back - 1]) <= overlap:
            back -= 1
            length += len(pieces[back])
        start = back


def language_of(text: str) -> str:
    """The language of a text in words for a prompt, e.g. "German"."""
    words = re.findall(r"[^\W\d_]+", text[:20_000].lower())
    counts = {name: sum(words.count(w) for w in marks) for name, marks in _WORDS.items()}
    best, second = sorted(counts, key=counts.get, reverse=True)[:2]
    if counts[best] >= 3 and counts[best] > counts[second] * 1.3:
        return best
    return "the language the text is written in"


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def same_result(a: Item, b: Item) -> bool:
    """Whether two neighbouring parts both returned this result from the text they share."""
    if a.term != b.term:
        return False
    if a.quote and b.quote:
        one, two = sorted((_plain(a.quote), _plain(b.quote)), key=len)
        if one == two:
            return True
        if len(one) < 15 or one not in two:
            return False
    return SequenceMatcher(None, _plain(a.text), _plain(b.text)).ratio() > 0.7


def merge_items(parts: list[tuple[str, list[Item]]]) -> list[Item]:
    """The results of all parts, without those found twice in an overlap."""
    merged: list[Item] = []
    before: list[Item] = []
    text_before = ""
    for text, items in parts:
        shared = _plain(text_before)
        new = [
            i
            for i in items
            if not (
                (not i.quote or _plain(i.quote) in shared)
                and any(same_result(i, old) for old in before)
            )
        ]
        merged += new
        before, text_before = items, text
    return merged


def merge_topics(lists: list[list[str]], limit: int) -> list[str]:
    """The topics of all parts: those of several parts first, then in order of appearance."""
    names: dict[str, str] = {}
    counts: dict[str, int] = {}
    for rank in range(max(map(len, lists), default=0)):
        for topics in lists:
            if rank < len(topics):
                key = topics[rank].casefold()
                names.setdefault(key, topics[rank])
                counts[key] = counts.get(key, 0) + 1
    order = list(names)
    return [names[k] for k in sorted(order, key=lambda k: (-counts[k], order.index(k)))][:limit]
