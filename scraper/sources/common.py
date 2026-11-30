"""Shared HTTP helpers and parsing utilities for portal scrapers."""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Optional

import requests

from scraper.config import HTTP_HEADERS


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HTTP_HEADERS)
    return s


def fetch_html(session: requests.Session, url: str, delay: float = 0.35, timeout: int = 12) -> tuple[int, str]:
    time.sleep(delay)
    for attempt in range(2):
        try:
            resp = session.get(url, timeout=timeout)
            if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "latin-1"):
                resp.encoding = "utf-8"
            return resp.status_code, resp.text
        except requests.RequestException:
            if attempt == 1:
                raise
            time.sleep(0.8)
    return 0, ""


def parse_ars_number(text: str) -> Optional[int]:
    """Parse Argentine formatted number like '$ 850.000' or '850000'."""
    if not text:
        return None
    cleaned = re.sub(r"[^\d]", "", text)
    if not cleaned:
        return None
    val = int(cleaned)
    return val if val > 0 else None


def parse_int_from_text(text: str) -> Optional[int]:
    m = re.search(r"(\d+)", text or "")
    return int(m.group(1)) if m else None
