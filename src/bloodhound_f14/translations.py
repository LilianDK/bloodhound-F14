"""Protocols written in the UI, in German and English.

The stored document keeps the text as it was written, and the analysis reads only that. The
translation is for reading and is kept beside it in data/translations.db together with its lineage.
Rules and prompt are in bilingual.py, the storage is in bilingual_texts.py. Uploaded documents and
everything the LLM wrote are not translated.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator

from bs4 import BeautifulSoup

from bloodhound_f14 import paths
from bloodhound_f14.bilingual import Worker, language
from bloodhound_f14.bilingual_texts import Texts
from bloodhound_f14.config import settings
from bloodhound_f14.llm import llm_client
from bloodhound_f14.protocol import DATE, LANGUAGE_META, PARTICIPANTS

PATTERNS = ("*.text",)
TIMEOUT = 300  # seconds per text
_log = logging.getLogger("translation")


def read_protocol(content: bytes) -> tuple[str, list[dict]] | None:
    """Language and blocks {"kind", "text"} of a protocol written in the UI, None for any other
    document. Date, participants and title are not in the blocks: names and numbers stay as is."""
    if LANGUAGE_META.encode() not in content:
        return None
    soup = BeautifulSoup(content.decode("utf-8", errors="replace"), "html.parser")
    meta, main = soup.find("meta", attrs={"name": LANGUAGE_META}), soup.find(id="main-content")
    if meta is None or main is None:
        return None
    blocks = [
        {"kind": tag.name, "text": tag.get_text().strip()}
        for tag in main.find_all(("h2", "li", "p"))
        if not (tag.name == "p" and tag.get_text().startswith((DATE, PARTICIPANTS)))
    ]
    return language(meta.get("content")), blocks


def _place(name: str) -> str:
    return f"protocol/{name}"


def _documents() -> Iterator[tuple[str, list[dict], tuple[str, ...]]]:
    if not paths.STORE_DIR.is_dir():
        return
    for path in paths.STORE_DIR.iterdir():
        if path.suffix.lower() in paths.HTML_SUFFIXES and (
            found := read_protocol(path.read_bytes())
        ):
            yield _place(path.name), found[1], PATTERNS


texts = Texts(lambda: paths.STORE_DIR.parent / "translations.db", _documents)


def _ask(prompt: str) -> str | None:
    cfg = settings()
    try:
        response = llm_client(TIMEOUT).chat(
            model=cfg.llm_model,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0, "num_ctx": cfg.llm_context},
        )
        return response.message.content or ""
    except Exception as exc:  # noqa: BLE001  whatever it was: the translation stays pending until later
        _log.warning("model not usable for translations: %s", type(exc).__name__)
        return None


worker = Worker(texts, _ask, lambda: settings().llm_model)


def accept(name: str, content: bytes) -> None:
    """A document was stored. If it is a protocol from the UI, its language becomes the source."""
    if found := read_protocol(content):
        lang, blocks = found
        texts.accept(_place(name), blocks, None, PATTERNS, lang)


def of_protocol(name: str, content: bytes, lang: str) -> dict | None:
    """The protocol in `lang`, how many texts still wait, and the lineage of its translations."""
    found = read_protocol(content)
    if found is None:
        return None
    source, blocks = found
    place = _place(name)
    return {
        "source": source,
        "blocks": texts.shown(place, blocks, PATTERNS, lang),
        "waiting": texts.waiting(place, blocks, PATTERNS),
        "log": texts.log(place),
    }
