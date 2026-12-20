"""Draw how topics evolve on a shared time axis, with months that open like an accordion.

Layout:
    - a horizontal time axis at the bottom, one segment per month, and an arrow labelled "t"
    - one lane per topic: the topic node on the left, a grey spine running through all months
    - a collapsed month is narrow and shows one summary node (meetings, results, conflicts)
    - an expanded month is wide, shows calendar-week ticks, every meeting as a dot at its date
      and the meeting's results as boxes stacked above (or, alternating, below) the dot
    - red dashed curves connect inconsistent results, yellow dotted curves repeated ones,
      violet curves related results of different topics (they run between lanes);
      a result in a collapsed month is represented by that month's summary node

Clicking a month label or a summary node toggles the month. Clicking a result opens a popup
with its source: meeting, document and the quoted passage. This runs in the browser, so
Python renders both variants of every month and a small script positions them.
"""

from __future__ import annotations

import calendar
import itertools
import json
import textwrap
from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape
from pathlib import Path

from bloodhound_f14 import theme
from bloodhound_f14.items import Finding, Item, Meeting

TERM_LABELS = {
    "decision": "Decision",
    "assumption": "Assumption",
    "risk": "Risk",
    "requirement": "Requirement",
    "action_item": "Action item",
    "issue": "Issue",
}
DARK_TERM_COLORS = {
    "decision": theme.AQUA,
    "assumption": theme.STEEL,
    "risk": theme.WHITE,
    "requirement": theme.CYAN,
    "action_item": theme.ICE,
    "issue": theme.CYAN_BRIGHT,
}
TERM_COLORS = {  # light mode
    "decision": theme.TEAL,
    "assumption": theme.STEEL_DARK,
    "risk": theme.NAVY_DEEP,
    "requirement": theme.BLUE,
    "action_item": theme.NAVY_LINE,
    "issue": theme.CYAN_BRIGHT,
}
KIND_LABELS = {"inconsistency": "conflict", "duplicate": "repeat", "relation": "relation"}

LIGHT = {
    "text": theme.NAVY_DEEP,
    "muted": theme.NAVY_LINE,
    "box": theme.WHITE,
    "conflict": theme.NAVY_DEEP,
    "duplicate": theme.CYAN_BRIGHT,
    "relation": theme.STEEL_DARK,
    "axis": theme.BLUE,
    "conflict_fill": theme.ICE,
    "repeat_fill": theme.ICE_LIGHT,
    "grid": theme.ICE_LIGHT,
    "spine": theme.STEEL,
    "dot": theme.NAVY_LINE,
    "topic": theme.NAVY,
    "topic_text": theme.WHITE,
    "halo": theme.WHITE,
    "bg": theme.WHITE,
    "button": theme.ICE_LIGHT,
    "summary_fill": theme.ICE_LIGHT,
    "link": theme.BLUE,
}
DARK = {
    "text": theme.WHITE,
    "muted": theme.ICE,
    "box": theme.NAVY_LIGHT,
    "conflict": theme.WHITE,
    "duplicate": theme.ICE,
    "relation": theme.STEEL,
    "axis": theme.CYAN_BRIGHT,
    "conflict_fill": theme.BLUE,
    "repeat_fill": theme.NAVY_LINE,
    "grid": theme.NAVY_LINE,
    "spine": theme.STEEL,
    "dot": theme.ICE,
    "topic": theme.CYAN,
    "topic_text": theme.NAVY_DEEP,
    "halo": theme.NAVY,
    "bg": theme.NAVY,
    "button": theme.NAVY_LIGHT,
    "summary_fill": theme.NAVY_LIGHT,
    "link": theme.CYAN,
}

BOX_W = 170
LINE_H = 13
WRAP = 30
GAP = 10  # vertical gap between stacked boxes
PAD = BOX_W // 2 + 6  # inner padding of an expanded month, keeps boxes inside the segment
MIN_SLOT = BOX_W + 24  # min distance between two meetings on the same side of the spine
MIN_LABEL = 140  # min distance between neighbouring meetings (their labels)
EXPANDED_BASE = 420  # width of an expanded month before stretching
COLLAPSED_W = 150
EMPTY_W = 80  # collapsed month without meetings
LEFT = 150  # room for the topic node
LABEL_BAND = 40  # meeting date + title under the spine
LANE_GAP = 30  # vertical space between two topic lanes
SUMMARY_R = 14


def _next_month(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _box_height(item: Item) -> int:
    lines = len(textwrap.wrap(item.text, WRAP)) or 1
    return 20 + lines * LINE_H + 8


def _text_lines(x: float, y: float, lines: list[str], **attrs: str) -> str:
    extra = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    spans = "".join(
        f'<tspan x="{x:.1f}" dy="{0 if n == 0 else LINE_H}">{escape(line)}</tspan>'
        for n, line in enumerate(lines)
    )
    return f'<text x="{x:.1f}" y="{y:.1f}" {extra}>{spans}</text>'


Entries = list[tuple[Meeting, list[Item]]]


@dataclass
class _Month:
    """One month segment; `lanes[n]` holds lane n's meetings in this month, by date."""

    start: date
    lanes: list[dict[date, Entries]] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.start:%Y-%m}"

    @property
    def days(self) -> int:
        return calendar.monthrange(self.start.year, self.start.month)[1]

    def dates(self) -> list[date]:
        """All meeting dates of all lanes, sorted (shared columns across lanes)."""
        return sorted({d for lane in self.lanes for d in lane})

    def items(self, lane: int) -> list[Item]:
        return [i for entries in self.lanes[lane].values() for _, its in entries for i in its]

    def meetings(self, lane: int) -> list[Meeting]:
        return [m for entries in self.lanes[lane].values() for m, _ in entries]

    def ppd(self) -> float:
        """Pixels per day inside the expanded month, stretched so boxes don't overlap."""
        ppd = (EXPANDED_BASE - 2 * PAD) / self.days
        dates = self.dates()
        for a, b in itertools.pairwise(dates):
            ppd = max(ppd, MIN_LABEL / max((b - a).days, 1))
        for a, b in zip(dates, dates[2:], strict=False):
            ppd = max(ppd, MIN_SLOT / max((b - a).days, 1))
        return ppd

    def x_of(self, d: date, ppd: float) -> float:
        return PAD + (d.day - 0.5) * ppd

    def expanded_width(self) -> int:
        return round(2 * PAD + self.days * self.ppd())

    def collapsed_width(self) -> int:
        return COLLAPSED_W if any(self.lanes) else EMPTY_W

    def above(self) -> dict[date, bool]:
        """Columns alternate above/below the spine, the same way in every lane."""
        return {d: n % 2 == 0 for n, d in enumerate(self.dates())}

    def stack_height(self, lane: int, d: date) -> int:
        boxes = [_box_height(i) for _, items in self.lanes[lane].get(d, []) for i in items]
        return sum(boxes) + GAP * max(len(boxes) - 1, 0)


def _months(lanes: list[tuple[str, Entries]]) -> list[_Month]:
    all_dates = [m.date for _, lineage in lanes for m, _ in lineage]
    first, last = min(all_dates).replace(day=1), max(all_dates).replace(day=1)
    months: dict[str, _Month] = {}
    d = first
    while d <= last:
        months[f"{d:%Y-%m}"] = _Month(d, [{} for _ in lanes])
        d = _next_month(d)
    for n, (_, lineage) in enumerate(lanes):
        for meeting, items in lineage:
            month = months[f"{meeting.date:%Y-%m}"]
            month.lanes[n].setdefault(meeting.date, []).append((meeting, items))
    return list(months.values())


@dataclass
class _Lane:
    topic: str
    spine_y: float
    top: float
    bottom: float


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
) -> tuple[str, int]:
    """Return (html, height): one lane per topic on a shared time axis. `links` maps document
    names to the URL of their stored original (linked in the source popup). `expanded` lists month
    keys ("2026-11") that start open; by default the latest month is open."""
    pal = DARK if dark else LIGHT
    term_colors = DARK_TERM_COLORS if dark else TERM_COLORS
    lanes = [(t, lineage) for t, lineage in lanes if lineage]
    if not lanes:
        return "<p>No meetings for the selected topics.</p>", 40

    months = _months(lanes)
    if expanded is None:
        expanded = [months[-1].key]

    # Vertical layout is fixed (based on all months expanded) so toggling never jumps.
    geometry: list[_Lane] = []
    y = 60.0
    for n, (topic, _) in enumerate(lanes):
        top_need = bottom_need = 0
        for month in months:
            above = month.above()
            for d in month.lanes[n]:
                h = month.stack_height(n, d)
                if above[d]:
                    top_need = max(top_need, h)
                else:
                    bottom_need = max(bottom_need, h)
        top = y
        spine_y = top + 20 + top_need + 30
        bottom = spine_y + LABEL_BAND + (bottom_need + 30 if bottom_need else 10)
        geometry.append(_Lane(topic, spine_y, top, bottom))
        y = bottom + LANE_GAP
    axis_y = y + 10
    height = int(axis_y + 60)

    conflicted = {i for f in findings if f.kind == "inconsistency" for i in f.item_ids}
    repeated = {i for f in findings if f.kind == "duplicate" for i in f.item_ids}

    groups: list[str] = []
    item_month: dict[str, str] = {}
    item_lane: dict[str, int] = {}
    for month in months:
        for n in range(len(lanes)):
            for i in month.items(n):
                item_month[i.id], item_lane[i.id] = month.key, n
        groups.append(
            f'<g id="m-{month.key}" class="month" data-key="{month.key}">'
            + _expanded_variant(month, geometry, pal, term_colors, axis_y, conflicted, repeated)
            + _collapsed_variant(month, geometry, pal, axis_y, conflicted)
            + "</g>"
        )

    static = [
        (
            f'<path id="axis" d="M{LEFT - 20},{axis_y} H{LEFT}" fill="none" '
            f'stroke="{pal["axis"]}" stroke-width="3" stroke-linecap="round" '
            'marker-end="url(#arrow)"/>'
            f'<text id="axis-t" x="{LEFT}" y="{axis_y + 6}" font-size="17" font-weight="bold" '
            f'fill="{pal["axis"]}">t</text>'
        )
    ]
    for n, lane in enumerate(geometry):
        if n:  # faint separator between lanes
            sep = lane.top - LANE_GAP / 2
            static.append(
                f'<line class="lane-sep" x1="10" y1="{sep:.1f}" x2="{LEFT}" y2="{sep:.1f}" '
                f'stroke="{pal["grid"]}" stroke-width="1"/>'
            )
        topic_lines = textwrap.wrap(lane.topic, 16) or [lane.topic]
        th = 16 + LINE_H * len(topic_lines)
        static.append(
            f'<line x1="{LEFT - 30}" y1="{lane.spine_y}" x2="{LEFT}" y2="{lane.spine_y}" '
            f'stroke="{pal["spine"]}" stroke-width="4"/>'
            f'<rect x="10" y="{lane.spine_y - th / 2:.1f}" width="{LEFT - 40}" height="{th}" '
            f'rx="8" fill="{pal["topic"]}"/>'
            + _text_lines(
                10 + (LEFT - 40) / 2,
                lane.spine_y - th / 2 + 18,
                topic_lines,
                text_anchor="middle",
                font_size="12",
                font_weight="bold",
                fill=pal["topic_text"],
            )
        )
    defs = (
        "<defs>"
        f'<marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" '
        f'markerHeight="8" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{pal["axis"]}"/>'
        "</marker>"
        f'<marker id="arrow-inconsistency" viewBox="0 0 10 10" refX="8" refY="5" '
        f'markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{pal["conflict"]}"/></marker>'
        f'<marker id="arrow-duplicate" viewBox="0 0 10 10" refX="8" refY="5" '
        f'markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{pal["duplicate"]}"/></marker>'
        f'<marker id="arrow-relation" viewBox="0 0 10 10" refX="8" refY="5" '
        f'markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{pal["relation"]}"/></marker>'
        "</defs>"
    )
    svg = (
        f'<svg id="tl" xmlns="http://www.w3.org/2000/svg" height="{height}" '
        f'font-family="Helvetica, Arial, sans-serif">'
        + defs
        + "".join(static)
        + "".join(groups)
        + '<g id="findings"></g>'
        + "</svg>"
    )

    details = {}
    for topic, lineage in lanes:
        for meeting, its in lineage:
            for i in its:
                details[i.id] = {
                    "term": TERM_LABELS[i.term],
                    "color": term_colors[i.term],
                    "topic": topic,
                    "text": i.text,
                    "quote": i.quote,
                    "source": i.source,
                    "url": (links or {}).get(i.source),
                    "meeting": meeting.title,
                    "date": f"{meeting.date:%Y-%m-%d}",
                    "findings": [
                        {"kind": f.kind, "topic": f.topic, "text": f.explanation}
                        for f in findings
                        if i.id in f.item_ids
                    ],
                }

    data = {
        "left": LEFT,
        "axisY": axis_y,
        "spineYs": [lane.spine_y for lane in geometry],
        "summaryR": SUMMARY_R,
        "months": [
            {"key": m.key, "cw": m.collapsed_width(), "ew": m.expanded_width()} for m in months
        ],
        "expanded": expanded,
        "itemMonth": item_month,
        "itemLane": item_lane,
        "findings": [
            {
                "kind": f.kind,
                "topic": f.topic,
                "ids": list(f.item_ids),
                "explanation": f.explanation,
            }
            for f in findings
        ],
        "details": details,
        "labels": KIND_LABELS,
        "colors": {
            "inconsistency": pal["conflict"],
            "duplicate": pal["duplicate"],
            "relation": pal["relation"],
        },
        "halo": pal["halo"],
    }
    payload = json.dumps(data).replace("</", "<\\/")
    html = f"""
<style>
  body {{ margin: 0; background: transparent; color: {pal["text"]};
         font-family: Helvetica, Arial, sans-serif;
         color-scheme: {"dark" if dark else "light"}; }}
  .bar {{ display: flex; gap: 8px; align-items: center; margin: 0 0 4px 0; font-size: 12px; }}
  .bar button {{ background: {pal["button"]}; color: {pal["text"]}; border: 1px solid
                {pal["grid"]}; border-radius: 6px; padding: 3px 10px; cursor: pointer;
                font-size: 12px; }}
  .bar span {{ color: {pal["muted"]}; }}
  .wrap {{ overflow-x: auto; }}
  .toggle {{ cursor: pointer; }}
  .toggle:hover text {{ text-decoration: underline; }}
  .item {{ cursor: pointer; }}
  .item:hover rect {{ filter: drop-shadow(0 2px 4px rgba(0,0,0,.25)); }}
  #pop {{ position: absolute; display: none; z-index: 10; width: 360px; padding: 14px 16px;
          background: {pal["box"]}; color: {pal["text"]}; border: 1px solid {pal["grid"]};
          border-radius: 10px; box-shadow: 0 8px 28px rgba(0,0,0,.28); font-size: 13px; }}
  #pop .close {{ position: absolute; top: 6px; right: 10px; cursor: pointer; border: 0;
                 background: none; color: {pal["muted"]}; font-size: 18px; }}
  #pop .term {{ font-size: 11px; font-weight: bold; letter-spacing: .05em; }}
  #pop .topic {{ display: inline-block; margin-left: 6px; padding: 0 7px; border-radius: 9px;
                 border: 1px solid {pal["link"]}; font-size: 11px; }}
  #pop .text {{ margin: 6px 0 10px; font-weight: bold; line-height: 1.35; }}
  #pop .meta {{ color: {pal["muted"]}; font-size: 12px; line-height: 1.5; }}
  #pop blockquote {{ margin: 8px 0; padding: 6px 10px; border-left: 3px solid {pal["link"]};
                     background: {pal["button"]}; font-style: italic; line-height: 1.4; }}
  #pop a {{ color: {pal["link"]}; }}
  .edge {{ cursor: pointer; pointer-events: stroke; }}
  text.edge {{ pointer-events: all; }}
  #pop .why {{ margin-top: 8px; font-size: 11px; color: {pal["muted"]}; text-transform: uppercase;
              letter-spacing: .05em; }}
  #pop ul.linked {{ margin: 6px 0 0; padding-left: 18px; }}
  #pop ul.linked li {{ margin: 0 0 8px; line-height: 1.35; }}
  #pop .f {{ margin: 6px 0 0; font-size: 12px; line-height: 1.35; }}
  #pop .f b {{ text-transform: uppercase; font-size: 10px; letter-spacing: .05em; }}
</style>
<div class="bar">
  <button id="expand-all">Expand all</button>
  <button id="collapse-all">Collapse all</button>
  <span>Click a month on the axis to open or close it. Click a result for its source, a curve for the explanation.</span>
</div>
<div id="pop" role="dialog" aria-label="Source"></div>
<div class="wrap">{svg}</div>
<script id="tl-data" type="application/json">{payload}</script>
<script>{_SCRIPT}</script>
"""
    return html, height + 80  # toolbar above, scrollbar below


def _segment_frame(width: float, geometry: list[_Lane], pal: dict, axis_y: float) -> str:
    """Spines of all lanes, month boundary line and tick for one month variant."""
    spines = "".join(
        f'<line x1="0" y1="{lane.spine_y}" x2="{width}" y2="{lane.spine_y}" '
        f'stroke="{pal["spine"]}" stroke-width="4"/>'
        for lane in geometry
    )
    seps = "".join(
        f'<line x1="0" y1="{lane.top - LANE_GAP / 2:.1f}" x2="{width}" '
        f'y2="{lane.top - LANE_GAP / 2:.1f}" stroke="{pal["grid"]}" stroke-width="1"/>'
        for lane in geometry[1:]
    )
    return (
        seps + spines + f'<line x1="0" y1="20" x2="0" y2="{axis_y + 8}" stroke="{pal["grid"]}" '
        'stroke-width="1"/>'
        f'<line x1="0" y1="{axis_y - 8}" x2="0" y2="{axis_y + 8}" stroke="{pal["axis"]}" '
        'stroke-width="2"/>'
    )


def _expanded_variant(month, geometry, pal, term_colors, axis_y, conflicted, repeated) -> str:
    ppd = month.ppd()
    width = month.expanded_width()
    out = [f'<g class="exp" data-w="{width}">', _segment_frame(width, geometry, pal, axis_y)]
    d = month.start
    while d.month == month.start.month:
        if d.weekday() == 0:  # Monday starts a calendar week
            x = PAD + (d.day - 1) * ppd
            out.append(
                f'<line x1="{x:.1f}" y1="{axis_y - 5}" x2="{x:.1f}" y2="{axis_y + 5}" '
                f'stroke="{pal["axis"]}" stroke-width="1.5"/>'
                f'<line x1="{x:.1f}" y1="40" x2="{x:.1f}" y2="{axis_y - 5}" '
                f'stroke="{pal["grid"]}" stroke-width="1" stroke-dasharray="3,4"/>'
                f'<text x="{x + 3:.1f}" y="{axis_y - 8}" font-size="10" '
                f'fill="{pal["axis"]}">CW {d.isocalendar()[1]}</text>'
            )
        d += timedelta(days=1)
    out.append(
        f'<g class="toggle" data-key="{month.key}"><title>Collapse</title>'
        f'<rect x="0" y="{axis_y + 6}" width="{min(width, 140)}" height="30" '
        'fill="transparent"/>'
        f'<text x="4" y="{axis_y + 26}" font-size="14" font-weight="bold" '
        f'fill="{pal["axis"]}">▾ {calendar.month_name[month.start.month]} '
        f"{month.start.year}</text></g>"
    )

    above = month.above()
    connectors: list[str] = []
    boxes: list[str] = []
    for n, lane in enumerate(geometry):
        spine_y = lane.spine_y
        for col_date in sorted(month.lanes[n]):
            entries = month.lanes[n][col_date]
            x = month.x_of(col_date, ppd)
            has_conflict = any(i.id in conflicted for _, its in entries for i in its)
            dot = pal["conflict"] if has_conflict else pal["dot"]
            titles = " / ".join(m.title for m, _ in entries)
            label = [f"{col_date:%Y-%m-%d}", *textwrap.wrap(titles, 26)[:2]]
            boxes.append(
                f'<circle cx="{x:.1f}" cy="{spine_y}" r="8" fill="{dot}" '
                f'stroke="{pal["halo"]}" stroke-width="2"><title>{escape(titles)}</title>'
                "</circle>"
                + _text_lines(
                    x, spine_y + 24, label, text_anchor="middle", font_size="11",
                    fill=pal["muted"],
                )
            )  # fmt: skip
            y = spine_y - 30 if above[col_date] else spine_y + LABEL_BAND + 30
            for item in (i for _, its in entries for i in its):
                h = _box_height(item)
                top = y - h if above[col_date] else y
                color = term_colors[item.term]
                fill, stroke, sw = pal["box"], color, 1.5
                if item.id in conflicted:
                    fill, stroke, sw = pal["conflict_fill"], pal["conflict"], 3
                elif item.id in repeated:
                    fill, stroke, sw = pal["repeat_fill"], pal["duplicate"], 2
                edge = top + h if above[col_date] else top
                connectors.append(
                    f'<line x1="{x:.1f}" y1="{spine_y}" x2="{x:.1f}" y2="{edge:.1f}" '
                    f'stroke="{color}" stroke-width="1" stroke-dasharray="2,2"/>'
                )
                boxes.append(
                    f'<g id="it-{item.id}" class="item" data-id="{item.id}" data-x="{x - BOX_W / 2:.1f}" data-y="{top:.1f}" '
                    f'data-w="{BOX_W}" data-h="{h}">'
                    f"<title>{escape(TERM_LABELS[item.term])}: {escape(item.text)}</title>"
                    f'<rect x="{x - BOX_W / 2:.1f}" y="{top:.1f}" width="{BOX_W}" '
                    f'height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
                    f'<text x="{x:.1f}" y="{top + 14:.1f}" text-anchor="middle" '
                    f'font-size="10" font-weight="bold" fill="{color}">'
                    f"{TERM_LABELS[item.term].upper()}</text>"
                    + _text_lines(
                        x,
                        top + 30,
                        textwrap.wrap(item.text, WRAP),
                        text_anchor="middle",
                        font_size="11",
                        fill=pal["text"],
                    )
                    + "</g>"
                )
                y = top - GAP if above[col_date] else top + h + GAP
    out.extend(connectors)
    out.extend(boxes)
    out.append("</g>")
    return "".join(out)


def _collapsed_variant(month, geometry, pal, axis_y, conflicted) -> str:
    width = month.collapsed_width()
    cx = width / 2
    out = [
        f'<g class="col" data-w="{width}">',
        _segment_frame(width, geometry, pal, axis_y),
        (
            f'<g class="toggle" data-key="{month.key}"><title>Expand</title>'
            f'<rect x="0" y="{axis_y + 6}" width="{width}" height="30" fill="transparent"/>'
            f'<text x="4" y="{axis_y + 26}" font-size="14" font-weight="bold" '
            f'fill="{pal["axis"]}">▸ {month.start:%m/%y}</text></g>'
        ),
    ]
    for n, lane in enumerate(geometry):
        meetings, items = month.meetings(n), month.items(n)
        if not meetings:
            continue
        spine_y = lane.spine_y
        conflicts = sum(i.id in conflicted for i in items)
        color = pal["conflict"] if conflicts else pal["dot"]
        lines = [
            f"{len(meetings)} meeting{'s' * (len(meetings) != 1)}",
            f"{len(items)} result{'s' * (len(items) != 1)}",
        ]
        out.append(
            f'<g class="toggle" id="sum-{month.key}-{n}" data-key="{month.key}">'
            f"<title>{escape(', '.join(m.title for m in meetings))}</title>"
            f'<circle cx="{cx}" cy="{spine_y}" r="{SUMMARY_R}" fill="{pal["summary_fill"]}" '
            f'stroke="{color}" stroke-width="3"/>'
            f'<text x="{cx}" y="{spine_y + 4}" text-anchor="middle" font-size="11" '
            f'font-weight="bold" fill="{pal["text"]}">{len(meetings)}</text>'
            + _text_lines(
                cx, spine_y + 32, lines, text_anchor="middle", font_size="11", fill=pal["muted"]
            )
            + (
                f'<text x="{cx}" y="{spine_y + 32 + 2 * LINE_H}" text-anchor="middle" '
                f'font-size="11" font-weight="bold" fill="{pal["conflict"]}">'
                f"⚠ {conflicts} in conflict</text>"
                if conflicts
                else ""
            )
            + "</g>"
        )
    out.append("</g>")
    return "".join(out)


_SCRIPT = (Path(__file__).parent / "assets" / "timeline.js").read_text(encoding="utf-8")
