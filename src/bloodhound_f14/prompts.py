"""Render prompts and include definitions from definitions/.

Placeholders in a prompt:
    {{definition:risk}}   inserts the definition of one term
    {{definitions}}       inserts all definitions (DEFINITION_TERMS)
    {{name}}              inserts a custom variable, e.g. {{input}}
"""

from __future__ import annotations

import re
from pathlib import Path

from bloodhound_f14.paths import (
    DEFINITION_TERMS,
    DEFINITIONS_DIR,
    PROMPT_DIR,
    load_definition,
    load_prompt,
)

_PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z_]\w*)(?::(\w+))?\s*\}\}")


def format_definition(term: str, directory: Path = DEFINITIONS_DIR) -> str:
    """Definition wrapped in a tagged block so the model can clearly attribute it."""
    text = load_definition(term, directory).strip()
    return f'<definition term="{term}">\n{text}\n</definition>'


def render(template: str, definitions_dir: Path = DEFINITIONS_DIR, **variables: str) -> str:
    """Replace all placeholders in `template`. Unknown placeholders raise KeyError."""

    def replace(match: re.Match[str]) -> str:
        key, arg = match.group(1), match.group(2)
        if key == "definition" and arg:
            return format_definition(arg, definitions_dir)
        if key == "definitions" and not arg:
            return "\n\n".join(format_definition(t, definitions_dir) for t in DEFINITION_TERMS)
        if key in variables and not arg:
            return str(variables[key])
        raise KeyError(f"Unknown placeholder: {match.group(0)}")

    return _PLACEHOLDER.sub(replace, template)


def render_prompt(
    name: str,
    prompt_dir: Path = PROMPT_DIR,
    definitions_dir: Path = DEFINITIONS_DIR,
    **variables: str,
) -> str:
    """Load prompt/<name>(.md|.txt) and render it with definitions and variables."""
    return render(load_prompt(name, prompt_dir), definitions_dir, **variables)
