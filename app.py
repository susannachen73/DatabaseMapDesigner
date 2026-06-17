"""Database Map Designer – standalone launcher.

Run:  python app.py
  or: double-click Launch.bat

The browser opens automatically at the server URL.
Press Ctrl+C (or close the window) to stop.
"""
from __future__ import annotations

import os
import matplotlib
import sys
import webbrowser
from pathlib import Path
from threading import Timer

BASE_DIR = Path(__file__).parent

# Ensure local modules are importable regardless of working directory.
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Uvicorn reads sys.stdout.isatty() during logging setup.  When this
# process is spawned from a windowless parent the handles can be None,
# causing a crash before the server even starts.  Replace them early.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from dotenv import load_dotenv

load_dotenv(BASE_DIR / ".env")

from port_utils import find_free_port
import config
import uvicorn
from web_server import app as web_app

if __name__ == "__main__":
    config.WEB_PORT = find_free_port(config.WEB_PORT)
    url = f"http://127.0.0.1:{config.WEB_PORT}"
    print(f"Database Map Designer  ->  {url}")
    print("Press Ctrl+C to stop.\n")
    Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(
        web_app,
        host="127.0.0.1",
        port=config.WEB_PORT,
        log_level="warning",
        log_config=None,
    )
