import json
import re
import xml.etree.ElementTree as ET
from datetime import date

from bloodhound_f14 import theme
from bloodhound_f14.items import Finding, Item, Meeting, topic_lineage
from bloodhound_f14.logo import GRID, TAIL_B, TONGUE, TONGUE_LONG, TONGUE_SHORT, logo_svg
from bloodhound_f14.timeline_svg import PAD, topic_timeline_html, topics_timeline_html

MEETINGS = [
    Meeting("a.html", "Kickoff", date(2026, 11, 2)),
    Meeting("a2.html", "Review", date(2026, 11, 23)),
    Meeting("b.html", "Sync & review", date(2026, 12, 1)),
    Meeting("c.html", "Retro", date(2027, 2, 15)),
]
FIRST = Item("decision", "Use PostgreSQL <db>", date(2026, 11, 2), "a.html", "DB")
LATER = Item("decision", "Use MySQL", date(2026, 12, 1), "b.html", "DB")
ITEMS = [
    FIRST,
    Item("risk", "Slow", date(2026, 11, 23), "a2.html", "DB"),
    LATER,
    Item("risk", "Late", date(2027, 2, 15), "c.html", "DB"),
]


def _render(findings=(), **kw):
    html, height = topic_timeline_html(
        "DB", topic_lineage("DB", ITEMS, MEETINGS), list(findings), **kw
    )
    svg = re.search(r"<svg.*</svg>", html, re.DOTALL).group(0)
    data = json.loads(
        re.search(r'<script id="tl-data"[^>]*>(.*?)</script>', html, re.DOTALL).group(1)
    )
    return html, svg, data, height


def _month(svg: str, key: str) -> str:
    return re.search(rf'<g id="m-{key}".*?(?=<g id="m-|<g id="findings")', svg, re.DOTALL).group(0)


def test_one_segment_per_month_including_empty_months():
    _, svg, data, _ = _render()
    ET.fromstring(svg)  # valid XML (text is escaped)
    assert [m["key"] for m in data["months"]] == ["2026-11", "2026-12", "2027-01", "2027-02"]
    assert data["expanded"] == ["2027-02"]  # latest month open by default
    empty = next(m for m in data["months"] if m["key"] == "2027-01")
    assert empty["cw"] < next(m for m in data["months"] if m["key"] == "2026-11")["cw"]
    assert "sum-2027-01" not in svg  # no summary node for a month without meetings


def test_expanded_month_has_weeks_and_dates_in_place():
    _, svg, _, _ = _render()
    nov = _month(svg, "2026-11")
    exp = nov.split('class="col"')[0]
    # calendar weeks 45..48 start on Mondays in November 2026
    for cw in (45, 46, 47, 48):
        assert f">CW {cw}<" in exp
    xs = [float(x) for x in re.findall(r'<circle cx="([\d.]+)" cy', exp)]
    assert xs[0] > PAD - 1 and xs == sorted(xs)
    assert "November 2026" in exp


def test_collapsed_month_summarises():
    _, svg, _, _ = _render()
    col = _month(svg, "2026-11").split('class="col"')[1]
    assert "▸ 11/26" in col
    assert "2 meetings" in col and "2 results" in col


def test_findings_passed_to_script_and_dark_palette():
    finding = Finding("inconsistency", "DB", (FIRST.id, LATER.id), "Reversed </script>")
    html, svg, data, _ = _render([finding])
    dark, *_ = _render([finding], dark=True)
    assert data["findings"][0]["ids"] == [FIRST.id, LATER.id]
    assert data["itemMonth"][FIRST.id] == "2026-11"
    assert "<\\/script>" in html  # JSON cannot close the script tag early
    assert theme.ICE in svg and theme.NAVY_LIGHT in dark  # light and dark scheme
    assert "⚠ 1 in conflict" in _month(svg, "2026-11")


def test_close_meetings_stretch_month():
    meetings = [Meeting(s, s, date(2026, 1, d)) for s, d in (("a", 1), ("b", 2), ("c", 3))]
    items = [Item("risk", "x", m.date, m.source, "T") for m in meetings]
    html, _ = topic_timeline_html("T", topic_lineage("T", items, meetings), [])
    exp = re.search(r'class="exp".*?class="col"', html, re.DOTALL).group(0)
    xs = [float(x) for x in re.findall(r'<circle cx="([\d.]+)" cy', exp)]
    assert xs[1] - xs[0] >= 140  # neighbouring labels don't overlap
    assert xs[2] - xs[0] >= 194  # boxes on the same side of the spine don't overlap


def test_logo_svg_wags_tail():
    pixels = sum(c != "." for row in GRID for c in row)
    still = logo_svg(2, animated=False)
    ET.fromstring(still)
    assert still.count("<rect") == pixels + len(TONGUE_SHORT) and "<animate" not in still
    animated = logo_svg(2)
    ET.fromstring(animated)
    extra_tongue = len(TONGUE_LONG) - len(TONGUE_SHORT)
    drop = 1
    assert animated.count("<rect") == pixels + len(TAIL_B) + len(TONGUE_LONG) + drop
    # 2 tail frames + panting tongue + drool (position and visibility)
    assert animated.count("<animate") == 5
    assert extra_tongue == 1 and TONGUE in animated
    assert theme.CYAN in animated  # cyan body


def test_axis_is_one_animated_path():
    html, svg, data, _ = _render()
    assert '<path id="axis"' in svg and data["axisY"] > 0
    assert "requestAnimationFrame" in html and "prefers-reduced-motion" in html


def test_click_on_result_shows_source_record():
    quoted = Item("risk", "Late", date(2027, 2, 15), "c.html", "DB", quote="It will be <late>.")
    items = [*ITEMS[:3], quoted]
    finding = Finding("inconsistency", "DB", (FIRST.id, LATER.id), "Conflict")
    html, _ = topic_timeline_html("DB", topic_lineage("DB", items, MEETINGS), [finding])
    data = json.loads(
        re.search(r'<script id="tl-data"[^>]*>(.*?)</script>', html, re.DOTALL).group(1)
    )
    assert 'id="pop"' in html and 'class="item"' in html
    detail = data["details"][quoted.id]
    assert detail["quote"] == "It will be <late>." and detail["meeting"] == "Retro"
    assert detail["source"] == "c.html" and detail["date"] == "2027-02-15"
    assert data["details"][FIRST.id]["findings"][0]["text"] == "Conflict"


def test_relation_between_lanes():
    fe = Item("decision", "Postpone fixes", date(2026, 12, 1), "b.html", "FE")
    items = [*ITEMS, fe]
    rel = Finding("relation", "DB ↔ FE", (FIRST.id, fe.id), "Because")
    html, _ = topics_timeline_html(
        [(t, topic_lineage(t, items, MEETINGS)) for t in ("DB", "FE")], [rel]
    )
    data = json.loads(
        re.search(r'<script id="tl-data"[^>]*>(.*?)</script>', html, re.DOTALL).group(1)
    )
    assert data["itemLane"][FIRST.id] == 0 and data["itemLane"][fe.id] == 1
    assert data["findings"][0]["kind"] == "relation" and "relation" in data["colors"]
    assert 'id="arrow-relation"' in html
