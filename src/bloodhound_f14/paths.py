"""Central paths to the project folders and helpers to read their contents."""

from __future__ import annotations

import os
from pathlib import Path

# Project root: override with BLOODHOUND_ROOT, otherwise the current working directory.
PROJECT_ROOT = Path(os.environ.get("BLOODHOUND_ROOT", Path.cwd())).resolve()

INPUT_DIR = PROJECT_ROOT / "input"
CONFLUENCE_DIR = INPUT_DIR / "confluence"  # Confluence HTML exports
PROMPT_DIR = PROJECT_ROOT / "prompt"
DEFINITIONS_DIR = PROJECT_ROOT / "definitions"
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
CONFLUENCE_OUTPUT_DIR = OUTPUT_DIR / "confluence"  # extracted text, one .txt per page
PROCESSED_FILE = DATA_DIR / "processed.json"
ITEMS_FILE = DATA_DIR / "items.json"
MEETINGS_FILE = DATA_DIR / "meetings.json"
FINDINGS_FILE = DATA_DIR / "findings.json"
TRANSFERS_FILE = DATA_DIR / "transfers.json"  # results sent (or to be sent) to docsi
PROJECTS_FILE = DATA_DIR / "projects.json"  # projects and which documents belong to them
DOCSI_PROJECTS_FILE = DATA_DIR / "docsi_projects.json"  # last known docsi projects
STORE_DIR = DATA_DIR / "store"  # document store: the original files, one per document name

# Terms with one file <term>.md each in definitions/.
DEFINITION_TERMS = ("decision", "assumption", "risk", "requirement", "action_item", "issue")

HTML_SUFFIXES = (".html", ".htm")  # file types the pipeline can process


def _list_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.is_file() and not p.name.startswith("."))


def list_inputs(directory: Path = INPUT_DIR) -> list[Path]:
    """All files in the input folder including subfolders (hidden files excluded), sorted."""
    if not directory.is_dir():
        return []
    return sorted(
        p
        for p in directory.rglob("*")
        if p.is_file() and not any(part.startswith(".") for part in p.relative_to(directory).parts)
    )


def list_confluence_pages(directory: Path = CONFLUENCE_DIR) -> list[Path]:
    """All Confluence HTML exports in input/confluence (recursive), sorted."""
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.rglob("*") if p.suffix.lower() in HTML_SUFFIXES)


def output_file(page: Path, suffix: str) -> Path:
    """Where the output for a page below input/confluence goes, e.g. its text (".txt")."""
    return (CONFLUENCE_OUTPUT_DIR / page.relative_to(CONFLUENCE_DIR)).with_suffix(suffix)


def list_definitions(directory: Path = DEFINITIONS_DIR) -> list[Path]:
    """All files in the definitions folder (hidden files excluded), sorted."""
    return _list_files(directory)


def load_prompt(name: str, directory: Path = PROMPT_DIR) -> str:
    """Load a prompt from the prompt folder. `name` with or without .md/.txt extension."""
    for path in (directory / name, directory / f"{name}.md", directory / f"{name}.txt"):
        if path.is_file():
            return path.read_text(encoding="utf-8")
    raise FileNotFoundError(f"Prompt '{name}' not found in {directory}")


def load_definition(term: str, directory: Path = DEFINITIONS_DIR) -> str:
    """Load the definition of a term from definitions/<term>.md."""
    path = directory / f"{term}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Definition '{term}' not found in {directory}")
    return path.read_text(encoding="utf-8")


def load_all_definitions(directory: Path = DEFINITIONS_DIR) -> dict[str, str]:
    """Load all definitions in DEFINITION_TERMS as {term: text}."""
    return {term: load_definition(term, directory) for term in DEFINITION_TERMS}
