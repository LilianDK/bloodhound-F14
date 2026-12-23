"""The sample project shown by `bloodhound-f14-demo`: meetings, results, findings, summaries.

Three topics over four months:
    Database  - PostgreSQL vs. MySQL back and forth, a migration risk raised again and again
    Budget    - budget cut in the steering committee while teams keep planning with the old one
    Frontend  - React vs. Vue, accessibility requirement vs. design freeze

Quotes and findings refer to a result by its document and the first words of its text.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from bloodhound_f14.items import TOPIC_SEP, Finding, Item, Meeting

DB, BUDGET, FE = "Database", "Budget", "Frontend"

MEETINGS = [
    Meeting("kickoff.html", "Project kickoff", date(2026, 9, 3), (DB, BUDGET, FE)),
    Meeting("ux-01.html", "UX review", date(2026, 9, 10), (FE,)),
    Meeting("arch-01.html", "Architecture sync", date(2026, 9, 17), (DB,)),
    Meeting("finance-q3.html", "Finance review Q3", date(2026, 9, 24), (BUDGET,)),
    Meeting("arch-02.html", "Architecture sync", date(2026, 10, 1), (DB,)),
    Meeting("steering-q4.html", "Steering committee Q4", date(2026, 10, 8), (BUDGET,)),
    Meeting("arch-03.html", "Architecture sync", date(2026, 10, 15), (DB,)),
    Meeting("fe-guild-10.html", "Frontend guild", date(2026, 10, 13), (FE,)),
    Meeting("planning-10.html", "Sprint planning", date(2026, 10, 22), (DB, BUDGET, FE)),
    Meeting("arch-04.html", "Architecture sync", date(2026, 11, 5), (DB,)),
    Meeting("weekly-46.html", "Weekly team meeting", date(2026, 11, 12), (DB, BUDGET)),
    Meeting("roadmap-27.html", "Roadmap workshop 2027", date(2026, 11, 19), (BUDGET,)),
    Meeting("ux-02.html", "UX review", date(2026, 11, 26), (FE,)),
    Meeting("arch-05.html", "Architecture sync", date(2026, 12, 3), (DB,)),
    Meeting("steering-dec.html", "Steering committee December", date(2026, 12, 10), (BUDGET, FE)),
]


def _i(term: str, text: str, source: str, topic: str, when: date | None = None) -> Item:
    meeting = next(m for m in MEETINGS if m.source == source)
    return Item(term, text, when or meeting.date, source, topic)


_ITEMS = [
    # ---- Database
    _i("decision", "Use PostgreSQL as the main database.", "kickoff.html", DB),
    _i("assumption", "The legacy data fits into a single database instance.", "kickoff.html", DB),
    _i("risk", "Data migration from the legacy system may take longer than planned.", "arch-01.html", DB),
    _i("action_item", "Bob prepares a migration plan by Oct 1.", "arch-01.html", DB, date(2026, 10, 1)),
    _i("requirement", "The database must support row-level security.", "arch-02.html", DB),
    _i("issue", "The migration plan is not ready yet.", "arch-02.html", DB),
    _i("decision", "Use MySQL for the new services.", "arch-03.html", DB),
    _i("risk", "Data migration from the legacy system could be delayed.", "arch-03.html", DB),
    _i("action_item", "Carla sets up a MySQL test cluster.", "planning-10.html", DB),
    _i("issue", "Legacy data exceeds the storage of one instance (2.4 TB).", "arch-04.html", DB),
    _i("action_item", "Bob prepares a migration plan by Dec 1.", "arch-04.html", DB, date(2026, 12, 1)),
    _i("decision", "Shard the legacy data across three instances.", "weekly-46.html", DB),
    _i("risk", "Migration of the legacy data might slip into Q1.", "arch-05.html", DB),
    _i("decision", "Go-live of the new database is planned for Jan 15.", "arch-05.html", DB),
    # ---- Budget
    _i("assumption", "The budget for 2027 stays at 500k EUR.", "kickoff.html", BUDGET),
    _i("requirement", "All tooling costs must be approved by finance.", "finance-q3.html", BUDGET),
    _i("risk", "Cloud costs may exceed the forecast by 20 %.", "finance-q3.html", BUDGET),
    _i("decision", "Cut the 2027 budget to 350k EUR.", "steering-q4.html", BUDGET),
    _i("action_item", "Dana updates the cost forecast by Oct 31.", "steering-q4.html", BUDGET, date(2026, 10, 31)),
    _i("decision", "Buy three additional MySQL licenses (40k EUR).", "planning-10.html", BUDGET),
    _i("issue", "The cost forecast is still based on 500k EUR.", "weekly-46.html", BUDGET),
    _i("action_item", "Anna plans the 2027 roadmap with a 500k EUR budget.", "roadmap-27.html", BUDGET),
    _i("risk", "Cloud costs could be higher than forecast.", "roadmap-27.html", BUDGET),
    _i("decision", "Freeze new license purchases until Q2.", "steering-dec.html", BUDGET),
    # ---- Frontend
    _i("decision", "Build the new UI with React.", "kickoff.html", FE),
    _i("requirement", "The UI must meet WCAG 2.1 AA.", "ux-01.html", FE),
    _i("assumption", "The existing design system can be reused.", "ux-01.html", FE),
    _i("action_item", "Eva audits the design system for accessibility by Oct 10.", "ux-01.html", FE, date(2026, 10, 10)),
    _i("decision", "Use Vue for the customer portal.", "fe-guild-10.html", FE),
    _i("issue", "Design system colors fail contrast checks.", "fe-guild-10.html", FE),
    _i("risk", "Two frontend frameworks double the maintenance effort.", "planning-10.html", FE),
    _i("decision", "Design freeze for the portal on Nov 30.", "ux-02.html", FE),
    _i("issue", "Contrast problems in the design system are still open.", "ux-02.html", FE),
    _i("action_item", "Frank orders a commercial UI component library (15k EUR).", "ux-02.html", FE),
    _i("decision", "Postpone the accessibility fixes to 2027.", "steering-dec.html", FE),
]  # fmt: skip

# Source passages, as the minutes put it (the LLM copies them during extraction).
QUOTES = {
    "kickoff.html": {
        "Use PostgreSQL": "After a short discussion we agreed that PostgreSQL will be our main database. Everyone is familiar with it and it covers our needs.",
        "The legacy data fits": "Bob estimates the legacy data at well below 1 TB, so a single database instance should be enough.",
        "The budget": "Finance confirmed that we can plan 2027 with the same budget as this year, 500k EUR.",
        "Build the new UI": "The new UI will be built with React, in line with the other products of the company.",
    },
    "ux-01.html": {
        "The UI must meet": "Public customers require accessibility. The portal must meet WCAG 2.1 AA before go-live.",
        "The existing design": "We assume the existing design system can be reused as it is; no redesign is planned.",
        "Eva audits": "Eva will check the design system for accessibility problems and report back by Oct 10.",
    },
    "arch-01.html": {
        "Data migration": "Several people raised the concern that the migration from the legacy system may take longer than planned.",
        "Bob prepares": "Action: Bob prepares a migration plan, due Oct 1.",
    },
    "arch-02.html": {
        "The database must": "Security insists on row-level security for all customer tables.",
        "The migration plan": "The migration plan is not ready yet; Bob needs input from the legacy team.",
    },
    "finance-q3.html": {
        "All tooling costs": "From now on, every tooling or license cost has to be approved by finance before ordering.",
        "Cloud costs may": "Current trends show cloud costs could exceed the forecast by about 20 %.",
    },
    "steering-q4.html": {
        "Cut the": "Due to the company-wide savings target, the committee cuts the 2027 project budget to 350k EUR.",
        "Dana updates": "Dana will update the cost forecast to the new budget by Oct 31.",
    },
    "fe-guild-10.html": {
        "Use Vue": "The guild prefers Vue for the customer portal because of the existing component kit.",
        "Design system colors": "Eva's audit shows that several design system colors fail the WCAG contrast checks.",
    },
    "arch-03.html": {
        "Use MySQL": "For the new services we go with MySQL, the ops team already runs it.",
        "Data migration": "The migration from the legacy system could still be delayed; no mitigation yet.",
    },
    "planning-10.html": {
        "Carla sets up": "Carla sets up a MySQL test cluster in the next sprint.",
        "Buy three": "To run MySQL in production we buy three additional licenses for 40k EUR.",
        "Two frontend": "With React and Vue in parallel, the maintenance effort for the frontend doubles.",
    },
    "arch-04.html": {
        "Legacy data exceeds": "The measured legacy data volume is 2.4 TB, more than one instance can store.",
        "Bob prepares": "Action: Bob prepares the migration plan, new due date Dec 1.",
    },
    "weekly-46.html": {
        "Shard the": "We decided to shard the legacy data across three instances.",
        "The cost forecast": "The cost forecast is still based on the old 500k EUR budget.",
    },
    "roadmap-27.html": {
        "Anna plans": "Anna drafts the 2027 roadmap assuming a budget of 500k EUR.",
        "Cloud costs could": "Cloud costs could be higher than forecast; this was noted again.",
    },
    "ux-02.html": {
        "Design freeze": "The design for the portal is frozen on Nov 30.",
        "Contrast problems": "The contrast problems in the design system are still open.",
        "Frank orders": "To speed things up, Frank orders a commercial UI component library for 15k EUR this week.",
    },
    "arch-05.html": {
        "Migration of the legacy": "The migration of the legacy data might slip into Q1.",
        "Go-live": "Go-live of the new database is planned for Jan 15.",
    },
    "steering-dec.html": {
        "Freeze": "No new license purchases until Q2 2027.",
        "Postpone": "Because of the reduced budget, the accessibility fixes are postponed to 2027.",
    },
}


def _with_quote(item: Item) -> Item:
    quotes = QUOTES.get(item.source, {})
    return replace(item, quote=next((q for s, q in quotes.items() if item.text.startswith(s)), ""))


ITEMS = [_with_quote(i) for i in _ITEMS]


def _id(source: str, start: str) -> str:
    return next(i.id for i in ITEMS if i.source == source and i.text.startswith(start))


_FINDINGS = [
    ("inconsistency", DB, [("kickoff.html", "Use PostgreSQL"), ("arch-03.html", "Use MySQL")],
     ("The kickoff decided on PostgreSQL; the October architecture sync decided on MySQL "
     "without revising the earlier decision.")),
    ("inconsistency", DB, [("kickoff.html", "The legacy data fits"), ("arch-04.html", "Legacy data exceeds")],
     ("The kickoff assumed the legacy data fits into one instance, but it turned out to need "
     "2.4 TB; the assumption was never revised.")),
    ("inconsistency", DB, [("arch-05.html", "Migration of the legacy"), ("arch-05.html", "Go-live")],
     "Go-live is planned for Jan 15 while the migration it depends on may slip into Q1."),
    ("duplicate", DB, [("arch-01.html", "Data migration"), ("arch-03.html", "Data migration"),
                       ("arch-05.html", "Migration of the legacy")],
     "The migration delay risk was raised three times without a mitigation."),
    ("duplicate", DB, [("arch-01.html", "Bob prepares"), ("arch-04.html", "Bob prepares")],
     "The migration plan was assigned to Bob again with a new due date."),
    ("inconsistency", BUDGET, [("kickoff.html", "The budget"), ("steering-q4.html", "Cut the"),
                               ("roadmap-27.html", "Anna plans")],
     ("The steering committee cut the budget to 350k EUR, but the roadmap is still planned "
     "with the originally assumed 500k EUR.")),
    ("inconsistency", BUDGET, [("planning-10.html", "Buy three"), ("steering-dec.html", "Freeze")],
     ("Additional licenses were bought in October, then all license purchases were frozen "
     "without addressing the open order.")),
    ("duplicate", BUDGET, [("finance-q3.html", "Cloud costs may"), ("roadmap-27.html", "Cloud costs could")],
     "The cloud cost risk was raised again without new information."),
    ("inconsistency", FE, [("kickoff.html", "Build the new UI"), ("fe-guild-10.html", "Use Vue")],
     ("The kickoff chose React; the frontend guild picked Vue for the customer portal without "
     "revisiting that decision.")),
    ("inconsistency", FE, [("ux-01.html", "The UI must meet"), ("steering-dec.html", "Postpone")],
     ("WCAG 2.1 AA is a requirement, but the accessibility fixes were postponed to 2027.")),
    ("inconsistency", FE, [("ux-01.html", "The existing design"), ("fe-guild-10.html", "Design system colors")],
     ("The design system was assumed to be reusable, but its colors fail contrast checks.")),
    ("duplicate", FE, [("fe-guild-10.html", "Design system colors"), ("ux-02.html", "Contrast problems")],
     "The contrast issue was reported again without progress."),
    # ---- across topics
    ("relation", BUDGET + TOPIC_SEP + FE, [("steering-q4.html", "Cut the"), ("steering-dec.html", "Postpone")],
     "The accessibility fixes were postponed because of the budget cut."),
    ("inconsistency", BUDGET + TOPIC_SEP + FE, [("finance-q3.html", "All tooling costs"), ("ux-02.html", "Frank orders")],
     ("Finance requires approval for all tooling costs, but the frontend team orders a paid "
     "component library without mentioning an approval.")),
    ("relation", BUDGET + TOPIC_SEP + DB, [("arch-03.html", "Use MySQL"), ("planning-10.html", "Buy three")],
     "The switch to MySQL causes 40k EUR of license costs in the budget."),
]  # fmt: skip

FINDINGS = [
    Finding(kind, topic, tuple(_id(source, start) for source, start in refs), explanation)
    for kind, topic, refs, explanation in _FINDINGS
]


# Topics and Situation / Complication / Solution per document, as the LLM would produce them.
SUMMARIES: dict[str, dict[str, list[str]]] = {
    "kickoff.html": {
        "situation": ["New platform project starts with a 500k EUR budget.",
                      "Legacy system must be replaced within 2027."],
        "complication": [],
        "solution": ["PostgreSQL chosen as main database.", "React chosen for the new UI."],
    },
    "ux-01.html": {
        "situation": ["First UX review of the planned screens."],
        "complication": ["Accessibility (WCAG 2.1 AA) is mandatory for public customers."],
        "solution": ["Reuse the existing design system.", "Eva audits it for accessibility."],
    },
    "arch-01.html": {
        "situation": ["Migration of legacy data is being planned."],
        "complication": ["Migration may take longer than planned."],
        "solution": ["Bob prepares a migration plan by Oct 1."],
    },
    "finance-q3.html": {
        "situation": ["Quarterly review of project spending."],
        "complication": ["Cloud costs may exceed the forecast by 20 %."],
        "solution": ["Tooling costs need finance approval from now on."],
    },
    "arch-02.html": {
        "situation": ["Security requirements for the database were reviewed."],
        "complication": ["The migration plan is still missing."],
        "solution": [],
    },
    "steering-q4.html": {
        "situation": ["Steering committee reviewed the 2027 plan."],
        "complication": ["Company-wide savings target."],
        "solution": ["Budget cut to 350k EUR.", "Cost forecast to be updated by Oct 31."],
    },
    "fe-guild-10.html": {
        "situation": ["Frontend guild discussed the customer portal."],
        "complication": ["Design system colors fail contrast checks."],
        "solution": ["Vue chosen for the customer portal."],
    },
    "arch-03.html": {
        "situation": ["Database choice for the new services was revisited."],
        "complication": ["Migration risk is still open."],
        "solution": ["MySQL chosen for the new services."],
    },
    "planning-10.html": {
        "situation": ["Sprint planning for November."],
        "complication": ["Two frontend frameworks double maintenance."],
        "solution": ["MySQL test cluster and three extra licenses (40k EUR)."],
    },
    "arch-04.html": {
        "situation": ["Legacy data volume was measured."],
        "complication": ["2.4 TB do not fit into a single instance.", "Migration plan still late."],
        "solution": ["New due date for the migration plan: Dec 1."],
    },
    "weekly-46.html": {
        "situation": ["Weekly status of database and budget."],
        "complication": ["Cost forecast still assumes 500k EUR."],
        "solution": ["Shard the legacy data across three instances."],
    },
    "roadmap-27.html": {
        "situation": ["Roadmap 2027 is being drafted."],
        "complication": ["Roadmap uses the old budget of 500k EUR.", "Cloud cost risk remains."],
        "solution": [],
    },
    "ux-02.html": {
        "situation": ["Second UX review of the customer portal."],
        "complication": ["Contrast problems are still open."],
        "solution": ["Design freeze on Nov 30.", "Commercial UI component library ordered."],
    },
    "arch-05.html": {
        "situation": ["Go-live planning for the new database."],
        "complication": ["Migration might slip into Q1."],
        "solution": ["Go-live planned for Jan 15."],
    },
    "steering-dec.html": {
        "situation": ["Year-end steering committee."],
        "complication": ["Budget pressure continues."],
        "solution": ["Freeze license purchases until Q2.", "Postpone accessibility fixes to 2027."],
    },
    "api-reference.html": {
        "situation": ["Reference documentation of the public REST API."],
        "complication": [],
        "solution": [],
    },
}  # fmt: skip
