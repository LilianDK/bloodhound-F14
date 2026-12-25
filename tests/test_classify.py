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
    meeting_date, items, _ = Classifier(client=fake, prompt_dir=ROOT / "prompt").extract_items(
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


# ---- long documents --------------------------------------------------------------------------
class Reader:
    """A model that returns every line starting with "Beschluss" and has a real context limit."""

    def __init__(self, context: int, chars_per_token: float = 3.5):
        self.context, self.chars_per_token = context, chars_per_token
        self.prompts: list[str] = []
        self.options: list[dict] = []

    def chat(self, model, messages, *, format, options):
        prompt = messages[0]["content"]
        self.prompts.append(prompt)
        self.options.append(options)
        prompt = prompt[: int(self.context * self.chars_per_token)]
        needs = format["required"]
        if "topics" in needs:
            answer = {"topics": ["Betrieb"]}
        elif "reason" in needs:
            answer = {"is_meeting_documentation": True, "confidence": 1, "reason": "Protokoll"}
        elif "items" in needs:
            lines = prompt.split("Meeting documentation:\n")[-1].splitlines()
            answer = {
                "meeting_date": "2026-11-20" if "20.11.2026" in prompt else None,
                "items": [
                    {"type": "decision", "text": x, "topic": "Betrieb", "quote": x}
                    for x in lines
                    if x.startswith("Beschluss") and x.endswith(".")
                ],
            }
        else:
            answer = {"situation": ["S"], "complication": [], "solution": []}
        return SimpleNamespace(
            message=SimpleNamespace(content=json.dumps(answer)),
            done_reason="stop",
            prompt_eval_count=int(len(prompt) / self.chars_per_token),
        )


def _minutes(decisions: int) -> str:
    talk = "Wir haben lange über den Betrieb und die Kosten gesprochen und nicht alles geklärt.\n"
    lines = [f"Beschluss {n}: Server Nummer {n * 7} wird ersetzt.\n" for n in range(decisions)]
    return "Protokoll vom 20.11.2026\n" + "".join(talk * 6 + line for line in lines)


def _classify(client, text):
    return Classifier(client=client, prompt_dir=ROOT / "prompt").classify(text)


def test_long_minutes_are_read_to_the_end():
    text = _minutes(100)
    assert len(text) > 50_000
    model = Reader(8192)
    c = _classify(model, text)
    assert [i.text.split(":")[0] for i in c.items] == [f"Beschluss {n}" for n in range(100)]
    assert {i.date for i in c.items} == {date(2026, 11, 20)}  # known from the first part only
    assert c.unread == 0
    assert all(o["num_ctx"] == 8192 for o in model.options)
    assert any("part 2 of" in p and "2026-11-20" in p for p in model.prompts)


def test_smaller_server_than_configured_is_noticed():
    c = _classify(Reader(4096), _minutes(60))  # LLM_CONTEXT is 8192
    assert len(c.items) == 60
    assert c.unread == 0


def test_unread_text_is_reported():
    class Broken(Reader):
        def chat(self, model, messages, *, format, options):
            response = super().chat(model, messages, format=format, options=options)
            if "Beschluss 5:" in messages[0]["content"] and "items" in format["required"]:
                response.done_reason = "length"
            return response

    c = _classify(Broken(8192), _minutes(60))
    assert 0 < c.unread < 20
    assert 45 < len(c.items) < 60


def test_results_follow_the_language_of_the_document(monkeypatch):
    model = Reader(8192)
    _classify(model, _minutes(3))
    assert "sentence in German" in model.prompts[2]
    monkeypatch.setenv("RESULT_LANGUAGE", "English")
    model = Reader(8192)
    _classify(model, _minutes(3))
    assert "sentence in English" in model.prompts[2]


def test_many_results_are_compared_in_blocks():
    meetings = [Meeting("a.html", "A", date(2026, 1, 5)), Meeting("b.html", "B", date(2026, 2, 5))]
    items = [
        Item("decision", f"Entscheidung {n} " + "x" * 150, date(2026, 1, 5), src, "DB")
        for n in range(80)
        for src in ("a.html", "b.html")
    ]
    seen = set()

    class Pairs:
        def chat(self, model, messages, *, format, options):
            assert len(messages[0]["content"]) < 8192 * 3
            here = [i.id for i in items if f"[{i.id}]" in messages[0]["content"]]
            seen.update(frozenset((here[0], other)) for other in here[1:])
            both = [here[0], here[-1]]
            found = [{"kind": "duplicate", "item_ids": both, "explanation": "Doppelt gesagt"}]
            return SimpleNamespace(message=SimpleNamespace(content=json.dumps({"findings": found})))

    findings = Classifier(client=Pairs(), prompt_dir=ROOT / "prompt").analyze_topic(
        "DB", items, meetings
    )
    assert findings
    first = items[0].id
    assert {frozenset((first, i.id)) for i in items[1:]} <= seen
