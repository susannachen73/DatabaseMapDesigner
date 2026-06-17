"""Configuration for Database Map Designer."""
from __future__ import annotations

import os
from datetime import timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = "Database Map Designer"
APP_VERSION = "1.0.0"

DATABASE_URL = f"sqlite:///{BASE_DIR / 'database_map_designer.db'}"

WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", "9060"))

WINDOW_TITLE = APP_NAME
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 820

BG_DEEP = "#0a0a14"
BG_BASE = "#12122a"
ACCENT_TEAL = "#14a4ab"
ACCENT_PURPLE = "#7b2d8b"
TEXT_PRIMARY = "#e8e8f0"
TEXT_SECONDARY = "#8888aa"

try:
    from zoneinfo import ZoneInfo

    TZ = ZoneInfo("America/New_York")
except (KeyError, ImportError):
    TZ = timezone(timedelta(hours=-5))
