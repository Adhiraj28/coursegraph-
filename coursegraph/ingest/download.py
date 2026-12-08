"""Download the calendar PDF once and keep it in data/raw.

The local copy is the cache: if the file already exists it is never fetched
again, so the pipeline keeps working if the website changes or goes down.
"""
from __future__ import annotations

from pathlib import Path

import requests

from coursegraph import config


def download_calendar(force: bool = False) -> Path:
    path = config.CALENDAR_FILE
    if path.exists() and not force:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {config.CALENDAR_URL}")
    resp = requests.get(config.CALENDAR_URL, headers={"User-Agent": config.USER_AGENT}, timeout=300)
    resp.raise_for_status()
    if not resp.content.startswith(b"%PDF"):
        raise RuntimeError(f"{config.CALENDAR_URL} did not return a PDF")
    path.write_bytes(resp.content)
    return path
