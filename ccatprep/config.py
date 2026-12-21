"""Paths and port; every value can be overridden by an environment variable."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"
WEB_DIR = ROOT / "web"
DEFAULT_PORT = 4500


def port() -> int:
    raw = os.environ.get("CCATPREP_PORT", "")
    return int(raw) if raw.isdigit() else DEFAULT_PORT


def data_dir() -> Path:
    path = Path(os.environ.get("CCATPREP_DATA_DIR") or ROOT / "data")
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "ccat.db"
