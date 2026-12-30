#!/app/.venv/bin/python
"""Start the Streamlit UI. Seeds sample data on first start unless SEED_DEMO=0.

Python instead of a shell script: the hardened runtime image has no shell.
"""

import os
import subprocess
from pathlib import Path

if os.environ.get("SEED_DEMO", "1") in ("", "1") and not Path("data/meetings.json").is_file():
    subprocess.run(["bloodhound-f14-demo"], check=True)

ui = "bloodhound-f14-ui"
options = "--server.address 0.0.0.0 --server.port 8501 --server.headless true"
os.execvp(ui, [ui, *options.split()])
