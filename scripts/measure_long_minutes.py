"""Measure with the configured model how many results of long minutes are found.

    python scripts/measure_long_minutes.py

long_minutes.html is invented (German, about 31,000 characters). It contains 24 results between
plain discussion, listed in long_minutes.json. Run it from the project folder. Nothing is stored.
"""

import json
import re
import time
from pathlib import Path

from bloodhound_f14.classify import Classifier
from bloodhound_f14.extract import extract_file

HERE = Path(__file__).parent


def plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def main() -> None:
    text = extract_file(HERE / "long_minutes.html").text
    expected = json.loads((HERE / "long_minutes.json").read_text(encoding="utf-8"))
    start = time.time()
    c = Classifier().classify(text)
    print(f"{len(text)} characters, {time.time() - start:.0f} s, not read: {c.unread} %")

    def belongs(quote: str, item) -> bool:
        one, two = plain(quote), plain(item.quote)
        return one in two or (len(two) > 14 and two in one)

    hits = [[i for i in c.items if belongs(e["quote"], i)] for e in expected]
    pairs = list(zip(expected, hits, strict=True))
    extra = [i for i in c.items if not any(belongs(e["quote"], i) for e in expected)]
    print(f"found {sum(map(bool, hits))} of {len(expected)}, twice {sum(len(h) > 1 for h in hits)}")
    print(
        "quotes word for word:",
        sum(plain(i.quote) in plain(text) for i in c.items),
        "of",
        len(c.items),
    )
    print("missed:", *(e["quote"] for e, h in pairs if not h), sep="\n  ")
    other = [(e, h) for e, h in pairs if h and e["type"] not in {i.term for i in h}]
    print(
        "other type:", *(f"{e['type']} -> {h[0].term}: {e['quote']}" for e, h in other), sep="\n  "
    )
    print("extra:", *(f"{i.term}: {i.text}" for i in extra), sep="\n  ")
    print("all:", *(f"{i.term} | {i.topic} | {i.date} | {i.text}" for i in c.items), sep="\n  ")
    print("date:", c.meeting_date, "topics:", c.topics)
    print("summary:", c.situation, c.complication, c.solution, sep="\n  ")


if __name__ == "__main__":
    main()
