"""Geometry of the timeline graphic: month segments, topic lanes and text wrapping.

Pure arithmetic without any SVG, see timeline_svg.py for how the result looks.
"""

from __future__ import annotations

import calendar
import itertools
import textwrap
from dataclasses import dataclass, field
from datetime import date, timedelta

from bloodhound_f14.items import Item, Meeting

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
TOP = 60.0  # room above the first lane
LABEL_BAND = 40  # meeting date + title under the spine
BOX_OFFSET = 30  # distance of the first box from the spine (or from the label band)
LANE_GAP = 30  # vertical space between two topic lanes
SUMMARY_R = 14

Entries = list[tuple[Meeting, list[Item]]]


def box_height(item: Item) -> int:
    """Height of the box of one result, depending on how its text wraps."""
    lines = len(textwrap.wrap(item.text, WRAP)) or 1
    return 20 + lines * LINE_H + 8


@dataclass
class Month:
    """One month segment; `lanes[n]` holds lane n's meetings in this month, by date."""

    start: date  # first day of the month
    lanes: list[dict[date, Entries]] = field(
        default_factory=list
    )  # per topic: meetings and their results by date

    @property
    def key(self) -> str:
        return f"{self.start:%Y-%m}"

    @property
    def days(self) -> int:
        return calendar.monthrange(self.start.year, self.start.month)[1]

    def mondays(self) -> list[date]:
        """The days on which a calendar week starts."""
        days = (self.start + timedelta(days=n) for n in range(self.days))
        return [d for d in days if d.weekday() == 0]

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
        boxes = [box_height(i) for _, items in self.lanes[lane].get(d, []) for i in items]
        return sum(boxes) + GAP * max(len(boxes) - 1, 0)

    def stack_heights(self, lane: int) -> tuple[int, int]:
        """The tallest stack of boxes above and below the spine of a lane."""
        above = self.above()
        heights = {True: 0, False: 0}
        for d in self.lanes[lane]:
            heights[above[d]] = max(heights[above[d]], self.stack_height(lane, d))
        return heights[True], heights[False]


def build_months(lanes: list[tuple[str, Entries]]) -> list[Month]:
    """One segment for every month from the first to the last meeting, including empty ones."""
    all_dates = [m.date for _, lineage in lanes for m, _ in lineage]
    last = max(all_dates).replace(day=1)
    months: dict[str, Month] = {}
    d = min(all_dates).replace(day=1)
    while d <= last:
        month = Month(d, [{} for _ in lanes])
        months[month.key] = month
        d += timedelta(days=month.days)
    for n, (_, lineage) in enumerate(lanes):
        for meeting, items in lineage:
            columns = months[f"{meeting.date:%Y-%m}"].lanes[n]
            columns.setdefault(meeting.date, []).append((meeting, items))
    return list(months.values())


@dataclass
class Lane:
    """Vertical position of one topic."""

    topic: str  # name of the topic
    spine_y: float  # height of the grey line of the topic
    top: float  # upper edge
    bottom: float  # lower edge


def build_lanes(topics: list[str], months: list[Month]) -> list[Lane]:
    """Stack the lanes below each other. The heights are based on all months being expanded, so
    opening and closing months never moves anything vertically."""
    lanes: list[Lane] = []
    y = TOP
    for n, topic in enumerate(topics):
        heights = [month.stack_heights(n) for month in months]
        above = max(h for h, _ in heights)
        below = max(h for _, h in heights)
        spine_y = y + 20 + above + BOX_OFFSET
        bottom = spine_y + LABEL_BAND + (below + BOX_OFFSET if below else 10)
        lanes.append(Lane(topic, spine_y, y, bottom))
        y = bottom + LANE_GAP
    return lanes
