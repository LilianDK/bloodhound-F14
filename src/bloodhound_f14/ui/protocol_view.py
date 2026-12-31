"""A protocol written in the UI in the language of the reader, with the lineage of its translations."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from bloodhound_f14.protocol import TEMPLATE
from bloodhound_f14.translations import read_protocol
from bloodhound_f14.ui.api_client import API_ERRORS, api_url, protocol
from bloodhound_f14.ui.findings import plain
from bloodhound_f14.ui.german import GERMAN
from bloodhound_f14.ui.language import is_german, t

_FORMAT = {"h2": "**{}**", "li": "- {}", "p": "{}"}


def _headings() -> dict[str, str]:
    """The headings of the template in the language of the reader."""
    pairs = [
        (english.lstrip("# "), german.lstrip("# "))
        for english, german in zip(TEMPLATE.splitlines(), GERMAN[TEMPLATE].splitlines())
        if english.startswith("#")
    ]
    return dict(pairs) if is_german() else {german: english for english, german in pairs}


def show_protocol(name: str, content: bytes) -> None:
    """The translation above the original. Nothing for documents that were not written here."""
    found = read_protocol(content)
    if found is None:
        return
    language = "de" if is_german() else "en"
    try:
        result = protocol(name, language)
    except API_ERRORS as exc:
        st.info(t("The API at {url} did not answer ({error}).", url=api_url(), error=exc))
        return
    if result["waiting"]:
        st.info(t("Translation pending: {n} text(s)", n=result["waiting"]))
    if found[0] != language:
        headings = _headings()
        lines = [
            _FORMAT[b["kind"]].format(plain(headings.get(b["text"], b["text"])))
            for b in result["blocks"]
        ]
        st.markdown(t("**Translation**"))
        with st.container(border=True):
            st.markdown("\n\n".join(lines))
        st.markdown(t("**Original**"))
    if result["log"]:
        with st.expander(t("Translations")):
            for entry in result["log"]:
                _lineage(entry)


def _lineage(entry: dict) -> None:
    source, target = ("de", "en") if entry["source"] == "de" else ("en", "de")
    when = datetime.fromisoformat(entry["at"]).astimezone()
    st.caption(
        t(
            "{direction}, {time}, model {model}, prompt version {version}",
            direction=f"{source.upper()} → {target.upper()}",
            time=f"{when:%Y-%m-%d %H:%M}",
            model=plain(entry["model"]),
            version=entry["prompt_version"],
        )
    )
    left, right = st.columns(2)
    left.markdown(plain(entry[source]))
    right.markdown(plain(entry[target]))
