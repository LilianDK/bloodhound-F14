"""Draw how topics evolve on a shared time axis, with months that open like an accordion.

Layout:
    - a horizontal time axis at the bottom, one segment per month, and an arrow labelled "t"
    - one lane per topic: the topic node on the left, a grey spine running through all months
    - a collapsed month is narrow and shows one summary node (meetings, results, conflicts)
    - an expanded month is wide, shows calendar-week ticks, every meeting as a dot at its date
      and the meeting's results as boxes stacked above (or, alternating, below) the dot
    - dashed curves connect inconsistent results, dotted curves repeated ones, dash-dotted
      curves related results of different topics (they run between lanes);
      a result in a collapsed month is represented by that month's summary node

Clicking a month label or a summary node toggles the month. Clicking a result opens a popup
with its source: meeting, document and the quoted passage. This runs in the browser, so
Python renders both variants of every month and a small script positions them.

The work is split up like this:
    timeline_palette.py   labels and colours
    timeline_layout.py    where everything goes (months, lanes)
    timeline_svg.py       the SVG, the data for the script and the HTML page around them
    assets/timeline.css   style of the page; $names are colours of the palette
    assets/timeline.js    opens and closes months, draws the curves, shows the popups
"""

from __future__ import annotations

import calendar
import json
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
from string import Template

from bloodhound_f14.items import Finding, Item
from bloodhound_f14.timeline_layout import (
    BOX_OFFSET,
    BOX_W,
    GAP,
    LABEL_BAND,
    LANE_GAP,
    LEFT,
    LINE_H,
    PAD,
    SUMMARY_R,
    WRAP,
    Entries,
    Lane,
    Month,
    box_height,
    build_lanes,
    build_months,
)
from bloodhound_f14.timeline_palette import (
    DARK,
    DARK_TERM_COLORS,
    KIND_COLORS,
    KIND_LABELS,
    LIGHT,
    LIGHT_TERM_COLORS,
    TERM_LABELS,
)

HELP_TEXT = (
    "Click a month on the axis to open or close it. Click a result for its source, a curve for "
    "the explanation."
)
# Texts of assets/timeline.js, passed to the script in the language of the user
SCRIPT_TEXTS = (
    "click for details",
    "Close",
    "No source passage recorded.",
    "Meeting",
    "Document",
    "Explanation by the LLM",
    "No explanation given.",
)

_ASSETS = Path(__file__).parent / "assets"
_STYLE = Template((_ASSETS / "timeline.css").read_text(encoding="utf-8"))
_SCRIPT = (_ASSETS / "timeline.js").read_text(encoding="utf-8")


# ---- public functions ------------------------------------------------------------------------
def topic_timeline_html(
    topic: str,
    lineage: Entries,
    findings: list[Finding],
    dark: bool = False,
    expanded: list[str] | None = None,
) -> tuple[str, int]:
    """Single-topic version of `topics_timeline_html`."""
    return topics_timeline_html([(topic, lineage)], findings, dark, expanded)


def topics_timeline_html(
    lanes: list[tuple[str, Entries]],
    findings: list[Finding],
    dark: bool = False,
    expanded: list[str] | None = None,
    links: dict[str, str] | None = None,
    translate: Callable[[str], str] = str,
) -> tuple[str, int]:
    """Return (html, height): one lane per topic on a shared time axis. `links` maps document
    names to the URL of their stored original (linked in the source popup). `expanded` lists month
    keys ("2026-11") that start open; by default the latest month is open. `translate` turns the texts of the drawing into the
    language of the user."""
    lanes = [(topic, lineage) for topic, lineage in lanes if lineage]
    if not lanes:
        return f"<p>{translate('No meetings for the selected topics.')}</p>", 40

    scene = _Scene.build(lanes, findings, dark, translate)
    data = {
        **_script_data(scene, findings),
        "expanded": [scene.months[-1].key] if expanded is None else expanded,
        "details": _details(lanes, findings, scene, links or {}),
    }
    return _page(scene, data, dark), scene.height + 80  # toolbar above, scrollbar below


# ---- what is drawn ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _Scene:
    """Everything the drawing functions need to know."""

    months: list[Month]  # month segments, left to right
    lanes: list[Lane]  # one lane per topic
    axis_y: float  # height of the time axis
    pal: dict[str, str]  # colours of the light or dark theme
    term_colors: dict[str, str]  # colour per type of result
    conflicted: set[str]  # ids of results that are part of an inconsistency
    repeated: set[str]  # ids of results that are part of a repeated discussion
    t: Callable[[str], str]  # text in the language of the user

    @classmethod
    def build(
        cls,
        lanes: list[tuple[str, Entries]],
        findings: list[Finding],
        dark: bool,
        translate: Callable[[str], str] = str,
    ) -> _Scene:
        months = build_months(lanes)
        placed = build_lanes([topic for topic, _ in lanes], months)
        return cls(
            months=months,
            lanes=placed,
            axis_y=placed[-1].bottom + LANE_GAP + 10,
            pal=DARK if dark else LIGHT,
            term_colors=DARK_TERM_COLORS if dark else LIGHT_TERM_COLORS,
            conflicted={i for f in findings if f.kind == "inconsistency" for i in f.item_ids},
            repeated={i for f in findings if f.kind == "duplicate" for i in f.item_ids},
            t=translate,
        )

    @property
    def height(self) -> int:
        return int(self.axis_y + 60)

    def box_style(self, item: Item) -> tuple[str, str, float]:
        """Fill, border colour and border width of a result: conflicts and repeats stand out."""
        if item.id in self.conflicted:
            return self.pal["conflict_fill"], self.pal["conflict"], 3
        if item.id in self.repeated:
            return self.pal["repeat_fill"], self.pal["duplicate"], 2
        return self.pal["box"], self.term_colors[item.term], 1.5


# ---- data for timeline.js --------------------------------------------------------------------
def _script_data(scene: _Scene, findings: list[Finding]) -> dict:
    """Positions, findings and colours the script needs to lay out months and draw curves."""
    placed = [
        (item.id, month.key, n)
        for month in scene.months
        for n in range(len(scene.lanes))
        for item in month.items(n)
    ]
    return {
        "left": LEFT,
        "axisY": scene.axis_y,
        "spineYs": [lane.spine_y for lane in scene.lanes],
        "summaryR": SUMMARY_R,
        "months": [
            {"key": m.key, "cw": m.collapsed_width(), "ew": m.expanded_width()}
            for m in scene.months
        ],
        "itemMonth": {item_id: key for item_id, key, _ in placed},
        "itemLane": {item_id: n for item_id, _, n in placed},
        "findings": [
            {
                "kind": f.kind,
                "topic": f.topic,
                "ids": list(f.item_ids),
                "explanation": f.explanation,
            }
            for f in findings
        ],
        "labels": {kind: scene.t(label) for kind, label in KIND_LABELS.items()},
        "texts": {text: scene.t(text) for text in SCRIPT_TEXTS},
        "colors": {kind: scene.pal[color] for kind, color in KIND_COLORS.items()},
        "halo": scene.pal["halo"],
    }


def _details(
    lanes: list[tuple[str, Entries]],
    findings: list[Finding],
    scene: _Scene,
    links: dict[str, str],
) -> dict[str, dict]:
    """What the popup of each result shows: item id -> its source record and findings."""
    return {
        item.id: {
            "term": scene.t(TERM_LABELS[item.term]),
            "color": scene.term_colors[item.term],
            "topic": topic,
            "text": item.text,
            "quote": item.quote,
            "source": item.source,
            "url": links.get(item.source),
            "meeting": meeting.title,
            "date": f"{meeting.date:%Y-%m-%d}",
            "findings": [
                {"kind": f.kind, "topic": f.topic, "text": f.explanation}
                for f in findings
                if item.id in f.item_ids
            ],
        }
        for topic, lineage in lanes
        for meeting, items in lineage
        for item in items
    }


# ---- page and SVG frame ----------------------------------------------------------------------
def _page(scene: _Scene, data: dict, dark: bool) -> str:
    style = _STYLE.substitute(scene.pal, color_scheme="dark" if dark else "light")
    payload = json.dumps(data).replace("</", "<\\/")  # must not close the script tag early
    return f"""
<style>
{style}</style>
<div class="bar">
  <button id="expand-all">{scene.t("Expand all")}</button>
  <button id="collapse-all">{scene.t("Collapse all")}</button>
  <span>{scene.t(HELP_TEXT)}</span>
</div>
<div id="pop" role="dialog" aria-label="{scene.t("Source")}"></div>
<div class="wrap">{_svg(scene)}</div>
<script id="tl-data" type="application/json">{payload}</script>
<script>{_SCRIPT}</script>
"""


def _svg(scene: _Scene) -> str:
    months = "".join(
        f'<g id="m-{month.key}" class="month" data-key="{month.key}">'
        + _expanded_month(scene, month)
        + _collapsed_month(scene, month)
        + "</g>"
        for month in scene.months
    )
    return (
        f'<svg id="tl" xmlns="http://www.w3.org/2000/svg" height="{scene.height}" '
        f'font-family="Helvetica, Arial, sans-serif">'
        + _arrow_heads(scene.pal)
        + _axis(scene)
        + "".join(_topic_node(scene, n) for n in range(len(scene.lanes)))
        + months
        + '<g id="findings"></g>'
        + "</svg>"
    )


def _arrow_heads(pal: dict[str, str]) -> str:
    """Markers for the end of the time axis and of the curves of each finding kind."""

    def marker(name: str, size: int, color: str) -> str:
        return (
            f'<marker id="{name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="{size}" '
            f'markerHeight="{size}" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/>'
            "</marker>"
        )

    curves = (marker(f"arrow-{kind}", 6, pal[color]) for kind, color in KIND_COLORS.items())
    return "<defs>" + marker("arrow", 8, pal["axis"]) + "".join(curves) + "</defs>"


def _axis(scene: _Scene) -> str:
    """The time axis; the script stretches it to the width of all months."""
    y, color = scene.axis_y, scene.pal["axis"]
    return (
        f'<path id="axis" d="M{LEFT - 20},{y} H{LEFT}" fill="none" '
        f'stroke="{color}" stroke-width="3" stroke-linecap="round" '
        'marker-end="url(#arrow)"/>'
        f'<text id="axis-t" x="{LEFT}" y="{y + 6}" font-size="17" font-weight="bold" '
        f'fill="{color}">t</text>'
    )


def _topic_node(scene: _Scene, n: int) -> str:
    """The box with the topic name left of lane `n`, and the separator to the lane above."""
    pal, lane = scene.pal, scene.lanes[n]
    lines = textwrap.wrap(lane.topic, 16) or [lane.topic]
    width, height = LEFT - 40, 16 + LINE_H * len(lines)
    top = lane.spine_y - height / 2
    separator = ""
    if n:
        y = lane.top - LANE_GAP / 2
        separator = (
            f'<line class="lane-sep" x1="10" y1="{y:.1f}" x2="{LEFT}" y2="{y:.1f}" '
            f'stroke="{pal["grid"]}" stroke-width="1"/>'
        )
    return (
        separator + f'<line x1="{LEFT - 30}" y1="{lane.spine_y}" x2="{LEFT}" y2="{lane.spine_y}" '
        f'stroke="{pal["spine"]}" stroke-width="4"/>'
        f'<rect x="10" y="{top:.1f}" width="{width}" height="{height}" '
        f'rx="8" fill="{pal["topic"]}"/>'
        + _text_lines(
            10 + width / 2,
            top + 18,
            lines,
            text_anchor="middle",
            font_size="12",
            font_weight="bold",
            fill=pal["topic_text"],
        )
    )


def _text_lines(x: float, y: float, lines: list[str], **attrs: str) -> str:
    extra = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    spans = "".join(
        f'<tspan x="{x:.1f}" dy="{0 if n == 0 else LINE_H}">{escape(line)}</tspan>'
        for n, line in enumerate(lines)
    )
    return f'<text x="{x:.1f}" y="{y:.1f}" {extra}>{spans}</text>'


# ---- one month, both variants ----------------------------------------------------------------
def _month_frame(scene: _Scene, width: float) -> str:
    """Spines of all lanes, month boundary line and tick for one month variant."""
    pal, axis_y = scene.pal, scene.axis_y
    separators = "".join(
        f'<line x1="0" y1="{lane.top - LANE_GAP / 2:.1f}" x2="{width}" '
        f'y2="{lane.top - LANE_GAP / 2:.1f}" stroke="{pal["grid"]}" stroke-width="1"/>'
        for lane in scene.lanes[1:]
    )
    spines = "".join(
        f'<line x1="0" y1="{lane.spine_y}" x2="{width}" y2="{lane.spine_y}" '
        f'stroke="{pal["spine"]}" stroke-width="4"/>'
        for lane in scene.lanes
    )
    return (
        separators
        + spines
        + f'<line x1="0" y1="20" x2="0" y2="{axis_y + 8}" stroke="{pal["grid"]}" '
        'stroke-width="1"/>'
        f'<line x1="0" y1="{axis_y - 8}" x2="0" y2="{axis_y + 8}" stroke="{pal["axis"]}" '
        'stroke-width="2"/>'
    )


def _month_label(scene: _Scene, month: Month, tooltip: str, text: str, width: float) -> str:
    """Clickable month name below the axis."""
    y = scene.axis_y
    return (
        f'<g class="toggle" data-key="{month.key}"><title>{tooltip}</title>'
        f'<rect x="0" y="{y + 6}" width="{width}" height="30" fill="transparent"/>'
        f'<text x="4" y="{y + 26}" font-size="14" font-weight="bold" '
        f'fill="{scene.pal["axis"]}">{text}</text></g>'
    )


def _expanded_month(scene: _Scene, month: Month) -> str:
    width = month.expanded_width()
    name = f"▾ {scene.t(calendar.month_name[month.start.month])} {month.start.year}"
    connectors: list[str] = []  # drawn first, so they stay behind all boxes
    boxes: list[str] = []
    for n, lane in enumerate(scene.lanes):
        for day in sorted(month.lanes[n]):
            lines, column = _meeting_column(scene, month, n, lane.spine_y, day)
            connectors += lines
            boxes += column
    return (
        f'<g class="exp" data-w="{width}">'
        + _month_frame(scene, width)
        + _week_ticks(scene, month)
        + _month_label(scene, month, scene.t("Collapse"), name, min(width, 140))
        + "".join(connectors)
        + "".join(boxes)
        + "</g>"
    )


def _week_ticks(scene: _Scene, month: Month) -> str:
    """A tick on the axis, a dotted line and the number of every calendar week."""
    ppd, pal, axis_y = month.ppd(), scene.pal, scene.axis_y
    out = []
    for monday in month.mondays():
        x = PAD + (monday.day - 1) * ppd
        out.append(
            f'<line x1="{x:.1f}" y1="{axis_y - 5}" x2="{x:.1f}" y2="{axis_y + 5}" '
            f'stroke="{pal["axis"]}" stroke-width="1.5"/>'
            f'<line x1="{x:.1f}" y1="40" x2="{x:.1f}" y2="{axis_y - 5}" '
            f'stroke="{pal["grid"]}" stroke-width="1" stroke-dasharray="3,4"/>'
            f'<text x="{x + 3:.1f}" y="{axis_y - 8}" font-size="10" '
            f'fill="{pal["axis"]}">{scene.t("CW")} {monday.isocalendar().week}</text>'
        )
    return "".join(out)


def _meeting_column(
    scene: _Scene, month: Month, lane: int, spine_y: float, day: date
) -> tuple[list[str], list[str]]:
    """The meetings of one lane on one day: dot, label and the stacked boxes of the results.
    Returns (connector lines, everything else)."""
    entries = month.lanes[lane][day]
    items = [i for _, its in entries for i in its]
    x = month.x_of(day, month.ppd())
    above = month.above()[day]

    connectors: list[str] = []
    drawn = [_meeting_dot(scene, x, spine_y, day, entries)]
    y = spine_y - BOX_OFFSET if above else spine_y + LABEL_BAND + BOX_OFFSET
    for item in items:
        height = box_height(item)
        top = y - height if above else y
        edge = top + height if above else top  # the side of the box that faces the spine
        connectors.append(
            f'<line x1="{x:.1f}" y1="{spine_y}" x2="{x:.1f}" y2="{edge:.1f}" '
            f'stroke="{scene.term_colors[item.term]}" stroke-width="1" stroke-dasharray="2,2"/>'
        )
        drawn.append(_item_box(scene, item, x, top, height))
        y = top - GAP if above else top + height + GAP
    return connectors, drawn


def _meeting_dot(scene: _Scene, x: float, spine_y: float, day: date, entries: Entries) -> str:
    """Dot on the spine with the date and the title(s) of the meeting(s) below it."""
    has_conflict = any(i.id in scene.conflicted for _, items in entries for i in items)
    color = scene.pal["conflict" if has_conflict else "dot"]
    titles = " / ".join(m.title for m, _ in entries)
    label = [f"{day:%Y-%m-%d}", *textwrap.wrap(titles, 26)[:2]]
    return (
        f'<circle cx="{x:.1f}" cy="{spine_y}" r="8" fill="{color}" '
        f'stroke="{scene.pal["halo"]}" stroke-width="2"><title>{escape(titles)}</title>'
        "</circle>"
        + _text_lines(
            x, spine_y + 24, label, text_anchor="middle", font_size="11", fill=scene.pal["muted"]
        )
    )


def _item_box(scene: _Scene, item: Item, x: float, top: float, height: int) -> str:
    """Box of one result, centred on `x`. The script reads its position from the data-* values."""
    left = x - BOX_W / 2
    label = scene.t(TERM_LABELS[item.term])
    fill, stroke, stroke_width = scene.box_style(item)
    return (
        f'<g id="it-{item.id}" class="item" data-id="{item.id}" data-x="{left:.1f}" '
        f'data-y="{top:.1f}" data-w="{BOX_W}" data-h="{height}">'
        f"<title>{escape(label)}: {escape(item.text)}</title>"
        f'<rect x="{left:.1f}" y="{top:.1f}" width="{BOX_W}" '
        f'height="{height}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
        f'<text x="{x:.1f}" y="{top + 14:.1f}" text-anchor="middle" '
        f'font-size="10" font-weight="bold" fill="{scene.term_colors[item.term]}">'
        f"{label.upper()}</text>"
        + _text_lines(
            x,
            top + 30,
            textwrap.wrap(item.text, WRAP),
            text_anchor="middle",
            font_size="11",
            fill=scene.pal["text"],
        )
        + "</g>"
    )


def _collapsed_month(scene: _Scene, month: Month) -> str:
    width = month.collapsed_width()
    return (
        f'<g class="col" data-w="{width}">'
        + _month_frame(scene, width)
        + _month_label(scene, month, scene.t("Expand"), f"▸ {month.start:%m/%y}", width)
        + "".join(_summary_node(scene, month, n) for n in range(len(scene.lanes)))
        + "</g>"
    )


def _summary_node(scene: _Scene, month: Month, lane: int) -> str:
    """Circle that stands for all meetings of one lane in a collapsed month."""
    meetings, items = month.meetings(lane), month.items(lane)
    if not meetings:
        return ""
    pal, spine_y = scene.pal, scene.lanes[lane].spine_y
    x = month.collapsed_width() / 2
    conflicts = sum(i.id in scene.conflicted for i in items)
    warning = (
        f'<text x="{x}" y="{spine_y + 32 + 2 * LINE_H}" text-anchor="middle" '
        f'font-size="11" font-weight="bold" fill="{pal["conflict"]}">'
        f"⚠ {conflicts} {scene.t('in conflict')}</text>"
        if conflicts
        else ""
    )
    return (
        f'<g class="toggle" id="sum-{month.key}-{lane}" data-key="{month.key}">'
        f"<title>{escape(', '.join(m.title for m in meetings))}</title>"
        f'<circle cx="{x}" cy="{spine_y}" r="{SUMMARY_R}" fill="{pal["summary_fill"]}" '
        f'stroke="{pal["conflict" if conflicts else "dot"]}" stroke-width="3"/>'
        f'<text x="{x}" y="{spine_y + 4}" text-anchor="middle" font-size="11" '
        f'font-weight="bold" fill="{pal["text"]}">{len(meetings)}</text>'
        + _text_lines(
            x,
            spine_y + 32,
            [
                _count(scene, len(meetings), "meeting", "meetings"),
                _count(scene, len(items), "result", "results"),
            ],
            text_anchor="middle",
            font_size="11",
            fill=pal["muted"],
        )
        + warning
        + "</g>"
    )


def _count(scene: _Scene, n: int, one: str, many: str) -> str:
    return f"{n} {scene.t(one if n == 1 else many)}"
