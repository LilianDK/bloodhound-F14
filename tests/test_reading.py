from datetime import date
from itertools import pairwise

from bloodhound_f14.items import Item
from bloodhound_f14.reading import language_of, merge_items, merge_topics, room, split_text


def _item(text, quote="", term="decision"):
    return Item(term, text, date(2026, 1, 1), "a.html", "T", quote)


def test_short_text_stays_whole():
    assert split_text("abc", 10) == ["abc"]


def test_parts_cover_everything_and_overlap():
    text = "".join(f"Zeile {n} mit etwas Text.\n" for n in range(500))
    parts = split_text(text, 2_000, 200)
    assert all(len(p) <= 2_000 for p in parts)
    lines = {line for p in parts for line in p.splitlines()}
    assert lines == set(text.splitlines())
    for one, two in pairwise(parts):
        assert two.splitlines()[0] in one


def test_one_endless_line_is_split_without_loss():
    text = " ".join(f"Wort{n}" for n in range(2_000)) + "".join(f"{n:05d}" for n in range(1_000))
    parts = split_text(text, 1_000, 200)
    assert all(len(p) <= 1_000 for p in parts)
    at = 0
    for p in parts:
        found = text.find(p)
        assert 0 <= found <= at
        at = max(at, found + len(p))
    assert at == len(text)


def test_room_keeps_space_for_the_answer():
    assert room(8192, 3_000) < 8192 * 2
    assert room(4096, 100_000) == 1_000


def test_results_of_the_overlap_count_once():
    port = "Wir nehmen künftig Port 8780."
    first = ("Anfang. " + port, [_item("Port wird 8780.", port)])
    second = (port + " Ende.", [_item("Künftig gilt Port 8780.", port), _item("Neu.", "Ende.")])
    assert [i.text for i in merge_items([first, second])] == ["Port wird 8780.", "Neu."]


def test_different_results_from_one_quote_are_kept():
    quote = "Wir kaufen A und mieten B."
    items = [_item("A wird gekauft.", quote), _item("B wird gemietet.", quote)]
    assert merge_items([(quote, items)]) == items


def test_same_words_later_in_the_minutes_are_kept():
    a = _item("Backup läuft nachts.", "Das Backup läuft nachts.")
    assert len(merge_items([("x", [a]), ("y", [a])])) == 2  # not in the shared text


def test_topics_of_several_parts_come_first():
    assert merge_topics([["Budget", "Betrieb"], ["Betrieb", "Team"]], 2) == ["Betrieb", "Budget"]


def test_language():
    assert language_of("Wir haben den Port nicht geändert und das ist gut.") == "German"
    assert language_of("We will use the new port and this is fine for the team.") == "English"
    assert "text is written in" in language_of("8770")
