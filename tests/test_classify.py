import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from bloodhound_f14.classify import Classifier
from bloodhound_f14.items import Item, Meeting

ROOT = Path(__file__).resolve().parents[1]


class FakeOllama:
    """Returns canned JSON answers and records the prompts it received."""

    def __init__(self, *answers: dict):
        self.answers = list(answers)
        self.calls: list[dict] = []

    def chat(self, model, messages, *, format, options):
        self.calls.append({"model": model, "prompt": messages[0]["content"], "format": format})
        return SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.answers.pop(0))))


def test_classify_two_steps():
    fake = FakeOllama(
        {"topics": ["Database", " Budget ", "", "Hiring", "A", "B", "C"]},
        {"is_meeting_documentation": True, "confidence": 0.9, "reason": "Has attendees"},
        {
            "meeting_date": "2026-11-20",
            "items": [
                {"type": "decision", "text": "Use PostgreSQL.", "date": None, "topic": "Budget"},
                {
                    "type": "action_item",
                    "text": "Anna sends quote by Dec 5.",
                    "date": "2026-12-05",
                    "topic": "Made up",
                },
                {"type": "bogus", "text": "dropped"},
                {"type": "risk", "text": "  "},
            ],
        },
        {
            "situation": ["Kickoff of the platform project."],
            "complication": [" ", "Budget is unclear."],
            "solution": ["Use PostgreSQL.", "b", "c", "d", "e"],
        },
    )
    c = Classifier(client=fake, model="m", prompt_dir=ROOT / "prompt").classify(
        "Minutes ...", known_topics=["Database", "Ops"]
    )

    assert c.topics == ["Database", "Budget", "Hiring", "A", "B"]
    assert c.is_meeting_documentation is True
    assert c.confidence == 0.9
    assert fake.calls[0]["model"] == "m"
    assert "Minutes ..." in fake.calls[0]["prompt"]
    assert "at most 5" in fake.calls[0]["prompt"]
    assert "Existing topics: Database, Ops" in fake.calls[0]["prompt"]
    assert "Database, Budget, Hiring, A, B" in fake.calls[1]["prompt"]
    assert fake.calls[1]["format"]["required"][0] == "is_meeting_documentation"

    # Step 3 prompt pulls in all definitions
    assert fake.calls[2]["prompt"].count("<definition term=") == 6
    assert c.meeting_date == date(2026, 11, 20)
    assert [(i.term, i.date, i.topic) for i in c.items] == [
        ("decision", date(2026, 11, 20), "Budget"),
        ("action_item", date(2026, 12, 5), "Database"),  # unknown topic -> first topic
    ]
    assert (
        "Assign each item to exactly one of these topics: Database, Budget"
        in (fake.calls[2]["prompt"])
    )

    # Step 4: Situation / Complication / Solution, empty bullets dropped, max 4 each
    assert "Situation – Complication – Solution" in fake.calls[3]["prompt"]
    assert c.situation == ["Kickoff of the platform project."]
    assert c.complication == ["Budget is unclear."]
    assert c.solution == ["Use PostgreSQL.", "b", "c", "d"]


def test_no_item_extraction_for_non_meeting():
    fake = FakeOllama(
        {"topics": ["Architecture"]},
        {"is_meeting_documentation": False, "confidence": 0.95, "reason": "Spec page"},
        {"situation": ["API reference."], "complication": [], "solution": []},
    )
    c = Classifier(client=fake, prompt_dir=ROOT / "prompt").classify("Spec ...")
    assert c.items == []
    assert len(fake.calls) == 3  # no item extraction, but still a summary
    assert c.situation == ["API reference."] and c.solution == []


def test_items_fall_back_to_given_date():
    fake = FakeOllama({"meeting_date": None, "items": [{"type": "issue", "text": "Server down"}]})
    meeting_date, items = Classifier(client=fake, prompt_dir=ROOT / "prompt").extract_items(
        "x", "page.html", fallback_date=date(2026, 1, 2)
    )
    assert meeting_date is None
    assert items[0].date == date(2026, 1, 2)
    assert items[0].source == "page.html"


def test_analyze_topic_finds_conflicts_across_meetings():
    meetings = [
        Meeting("a.html", "Kickoff", date(2026, 1, 5)),
        Meeting("b.html", "Sync", date(2026, 2, 5)),
    ]
    first = Item("decision", "Use PostgreSQL", date(2026, 1, 5), "a.html", "DB")
    later = Item("decision", "Use MySQL", date(2026, 2, 5), "b.html", "DB")
    other = Item("risk", "Ops risk", date(2026, 2, 5), "b.html", "Ops")
    fake = FakeOllama(
        {
            "findings": [
                {"kind": "inconsistency", "item_ids": [first.id, later.id], "explanation": "X"},
                {"kind": "duplicate", "item_ids": [first.id, "unknown"], "explanation": "Y"},
                {"kind": "bogus", "item_ids": [first.id, later.id], "explanation": "Z"},
            ]
        },
        {"findings": []},  # relations across topics
    )
    findings = Classifier(client=fake, prompt_dir=ROOT / "prompt").analyze(
        [first, later, other], meetings
    )
    # One call for DB ("Ops" has a single meeting and is skipped), one for relations
    assert len(fake.calls) == 2
    prompt = fake.calls[0]["prompt"]
    assert "Topic: DB" in prompt
    assert prompt.index(f"[{first.id}] 2026-01-05") < prompt.index(f"[{later.id}] 2026-02-05")
    assert prompt.count("<definition term=") == 6
    assert [(f.kind, f.item_ids) for f in findings] == [("inconsistency", (first.id, later.id))]


def test_analyze_relations_links_topics():
    meetings = [
        Meeting("a.html", "Steering", date(2026, 1, 5)),
        Meeting("b.html", "UX review", date(2026, 2, 5)),
    ]
    cut = Item("decision", "Cut the budget", date(2026, 1, 5), "a.html", "Budget")
    later = Item("decision", "Postpone fixes", date(2026, 2, 5), "b.html", "Frontend")
    same = Item("risk", "Another budget risk", date(2026, 2, 5), "b.html", "Budget")
    fake = FakeOllama(
        {
            "findings": [
                {"kind": "relation", "item_ids": [cut.id, later.id], "explanation": "Because"},
                {"kind": "duplicate", "item_ids": [cut.id, same.id], "explanation": "One topic"},
            ]
        }
    )
    findings = Classifier(client=fake, prompt_dir=ROOT / "prompt").analyze_relations(
        [cut, later, same], meetings
    )
    prompt = fake.calls[0]["prompt"]
    assert f"[{cut.id}] 2026-01-05 | Budget | decision" in prompt
    assert [(f.kind, f.topic, f.cross_topic) for f in findings] == [
        ("relation", "Budget ↔ Frontend", True)
    ]
