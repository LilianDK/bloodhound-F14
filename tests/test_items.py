from datetime import date

import pytest

from bloodhound_f14.items import (
    Finding,
    Item,
    Meeting,
    all_topics,
    build_timeline,
    items_by_meeting,
    load_findings,
    load_items,
    load_meetings,
    save_findings,
    save_items,
    save_meetings,
    topic_lineage,
)


def test_build_timeline_groups_by_month_and_week():
    items = [
        Item("risk", "r", date(2026, 11, 3), "a"),  # week 45
        Item("decision", "d", date(2026, 11, 20), "b"),  # week 47
        Item("issue", "i", date(2026, 11, 21), "b"),  # week 47
        Item("requirement", "q", date(2026, 10, 7), "c"),  # week 41
    ]
    tl = build_timeline(items)
    assert list(tl) == [(2026, 11), (2026, 10)]
    assert list(tl[(2026, 11)]) == [(2026, 47), (2026, 45)]
    assert [i.text for i in tl[(2026, 11)][(2026, 47)]] == ["i", "d"]


def test_week_spanning_year_boundary():
    # Jan 1 2027 is in ISO week 53 of 2026
    tl = build_timeline([Item("risk", "x", date(2027, 1, 1), "a")])
    assert list(tl[(2027, 1)]) == [(2026, 53)]


def test_unknown_term_rejected():
    with pytest.raises(ValueError):
        Item("bogus", "x", date(2026, 1, 1), "a")


def test_save_and_load(tmp_path):
    items = [
        Item("action_item", "Send quote", date(2026, 12, 5), "minutes.html"),
        Item("risk", "Late", date(2026, 12, 5), "minutes.html", "DB", quote="It may be late."),
    ]
    save_items(items, tmp_path / "items.json")
    assert load_items(tmp_path / "items.json") == items


def test_items_by_meeting_tree():
    items = [
        Item("risk", "r", date(2026, 1, 1), "a"),
        Item("decision", "d", date(2026, 1, 1), "a"),
        Item("issue", "i", date(2026, 1, 1), "b"),
    ]
    tree = items_by_meeting(items)
    assert list(tree["a"]) == ["decision", "risk"]  # DEFINITION_TERMS order
    assert [i.text for i in tree["b"]["issue"]] == ["i"]


def test_meetings_on_timeline_and_roundtrip(tmp_path):
    meetings = [Meeting("a.html", "Kickoff", date(2026, 11, 3), ("DB",))]
    save_meetings(meetings, tmp_path / "m.json")
    assert load_meetings(tmp_path / "m.json") == meetings
    assert list(build_timeline(meetings)[(2026, 11)]) == [(2026, 45)]


def test_item_id_is_stable_and_topic_defaults():
    a = Item("risk", "x", date(2026, 1, 1), "a.html")
    assert a.topic == "General"
    assert a.id == Item("risk", "x", date(2026, 5, 5), "a.html", "Other").id
    assert a.id != Item("risk", "y", date(2026, 1, 1), "a.html").id


def test_topic_lineage_is_chronological():
    meetings = [
        Meeting("late.html", "Late", date(2026, 3, 1)),
        Meeting("early.html", "Early", date(2026, 1, 1)),
    ]
    items = [
        Item("decision", "B", date(2026, 3, 1), "late.html", "DB"),
        Item("decision", "A", date(2026, 1, 1), "early.html", "DB"),
        Item("risk", "R", date(2026, 1, 1), "early.html", "Ops"),
        Item("risk", "orphan", date(2026, 1, 1), "unknown.html", "DB"),
    ]
    lineage = topic_lineage("DB", items, meetings)
    assert [(m.title, [i.text for i in its]) for m, its in lineage] == [
        ("Early", ["A"]),
        ("Late", ["B"]),
    ]
    assert all_topics(items) == ["DB", "Ops"]


def test_findings_roundtrip(tmp_path):
    findings = [Finding("inconsistency", "DB", ("a1", "b2"), "Conflict")]
    save_findings(findings, tmp_path / "f.json")
    assert load_findings(tmp_path / "f.json") == findings
