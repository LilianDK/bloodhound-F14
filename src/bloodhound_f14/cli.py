"""Command line entry points."""

from __future__ import annotations

import sys
from pathlib import Path

from bloodhound_f14 import __version__, theme
from bloodhound_f14.paths import (
    CONFLUENCE_DIR,
    DEFINITIONS_DIR,
    INPUT_DIR,
    PROMPT_DIR,
    list_confluence_pages,
    list_definitions,
    list_inputs,
)


def main() -> None:
    """`bloodhound-f14`: show the configured folders and how many files they hold."""
    print(f"bloodhound-f14 {__version__}")
    print(f"input:       {INPUT_DIR} ({len(list_inputs())} files)")
    print(f"confluence:  {CONFLUENCE_DIR} ({len(list_confluence_pages())} HTML files)")
    print(f"prompt:      {PROMPT_DIR}")
    print(f"definitions: {DEFINITIONS_DIR} ({len(list_definitions())} files)")


def run_ui() -> None:
    """Start the Streamlit UI (requires the 'ui' extra)."""
    from streamlit.web import cli as stcli

    defaults = [
        "--client.toolbarMode=minimal",  # no "Deploy" button
        "--theme.base=dark",
        f"--theme.primaryColor={theme.CYAN}",
        f"--theme.backgroundColor={theme.NAVY}",
        f"--theme.secondaryBackgroundColor={theme.NAVY_LIGHT}",
        f"--theme.textColor={theme.WHITE}",
        "--browser.gatherUsageStats=false",
    ]
    ui = str(Path(__file__).with_name("ui") / "app.py")
    sys.argv = ["streamlit", "run", ui, *defaults, *sys.argv[1:]]
    sys.exit(stcli.main())


def run_api() -> None:
    """Start the FastAPI extraction service (requires the 'api' extra)."""
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="bloodhound-f14 extraction service")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()
    uvicorn.run("bloodhound_f14.api:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
