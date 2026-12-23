"""JSON schemas of the LLM answers, one per prompt in prompt/ (see bloodhound_f14.classify)."""

from __future__ import annotations

from typing import Any

from bloodhound_f14.documents import SCS_PARTS
from bloodhound_f14.items import FINDING_KINDS
from bloodhound_f14.paths import DEFINITION_TERMS

MAX_SCS_POINTS = 4  # bullet points per part of the S/C/S summary


def _object(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    """Schema of an object; every property is required unless `required` says otherwise."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties) if required is None else required,
    }


def _list_of(items: dict[str, Any], **limits: int) -> dict[str, Any]:
    return {"type": "array", "items": items, **limits}


STRING = {"type": "string"}
OPTIONAL_STRING = {"type": ["string", "null"]}

TOPICS_SCHEMA = _object({"topics": _list_of(STRING)})

MEETING_SCHEMA = _object(
    {
        "is_meeting_documentation": {"type": "boolean"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": STRING,
    }
)

ITEMS_SCHEMA = _object(
    {
        "meeting_date": OPTIONAL_STRING,
        "items": _list_of(
            _object(
                {
                    "type": {"type": "string", "enum": list(DEFINITION_TERMS)},
                    "text": STRING,
                    "date": OPTIONAL_STRING,
                    "topic": STRING,
                    "quote": STRING,
                },
                required=["type", "text", "topic"],
            )
        ),
    }
)

FINDINGS_SCHEMA = _object(
    {
        "findings": _list_of(
            _object(
                {
                    "kind": {"type": "string", "enum": list(FINDING_KINDS)},
                    "item_ids": _list_of(STRING),
                    "explanation": {"type": "string", "minLength": 10},
                }
            )
        )
    }
)

SCS_SCHEMA = _object({part: _list_of(STRING, maxItems=MAX_SCS_POINTS) for part in SCS_PARTS})
