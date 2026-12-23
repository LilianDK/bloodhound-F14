"""Labels and colours of the timeline graphic, in a light and a dark variant."""

from __future__ import annotations

from bloodhound_f14 import theme

TERM_LABELS = {
    "decision": "Decision",
    "assumption": "Assumption",
    "risk": "Risk",
    "requirement": "Requirement",
    "action_item": "Action item",
    "issue": "Issue",
}
KIND_LABELS = {"inconsistency": "conflict", "duplicate": "repeat", "relation": "relation"}
# Finding kind -> its colour in LIGHT / DARK
KIND_COLORS = {"inconsistency": "conflict", "duplicate": "duplicate", "relation": "relation"}

DARK_TERM_COLORS = {
    "decision": theme.AQUA,
    "assumption": theme.STEEL,
    "risk": theme.WHITE,
    "requirement": theme.CYAN,
    "action_item": theme.ICE,
    "issue": theme.CYAN_BRIGHT,
}
LIGHT_TERM_COLORS = {
    "decision": theme.TEAL,
    "assumption": theme.STEEL_DARK,
    "risk": theme.NAVY_DEEP,
    "requirement": theme.BLUE,
    "action_item": theme.NAVY_LINE,
    "issue": theme.CYAN_BRIGHT,
}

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
