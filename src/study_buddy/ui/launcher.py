"""`study-buddy-ui` console script: runs the Streamlit app bundled in this package."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def run() -> None:
    from streamlit.web import cli as stcli

    app = Path(__file__).with_name("app.py")
    sys.argv = [
        "streamlit",
        "run",
        str(app),
        f"--server.port={os.getenv('UI_PORT', '8501')}",
        "--server.address=0.0.0.0",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
    ]
    sys.exit(stcli.main())
