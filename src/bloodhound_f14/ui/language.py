"""Language of the UI: English in the code, German from german.py.

The choice is part of the address (?lang=de), so it survives a reload and can be bookmarked.
Minutes, results and names are content and stay as they were written."""

from __future__ import annotations

import re

import streamlit as st

from bloodhound_f14.ui.german import GERMAN

# Messages of the API with values in them, e.g. "docsi answered with status 502".
_PATTERNS = [
    (re.compile(re.sub(r"\\{\w+\\}", "(.+?)", re.escape(text)) + "$"), german)
    for text, german in GERMAN.items()
    if "{" in text
]


def is_german() -> bool:
    """True if the user switched to German."""
    return st.query_params.get("lang") == "de"


def t(text: str, **values: object) -> str:
    """`text` in the chosen language, with {name} replaced by the values."""
    if is_german():
        text = GERMAN.get(text, text)
    return text.format(**values) if values else text


def message(text: str) -> str:
    """A message that arrives complete, e.g. the reason why the API refused something."""
    if not is_german() or text in GERMAN:
        return t(text)
    for pattern, german in _PATTERNS:
        if found := pattern.match(text):
            return re.sub(r"\{\w+\}", "{}", german).format(*found.groups())
    return text


def _switch() -> None:
    st.query_params["lang"] = "en" if is_german() else "de"


def language_button() -> None:
    """The button names the language it switches to, as in the other applications."""
    label, tip = ("EN", "Switch to English") if is_german() else ("DE", "Auf Deutsch umschalten")
    st.sidebar.button(label, key="language", help=tip, on_click=_switch)
