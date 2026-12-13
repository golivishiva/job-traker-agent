"""Date parsing for the formats found in Indian job posts."""
from __future__ import annotations

import re
from datetime import date
from typing import Optional

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

_PATTERNS = [
    # 2026-12-20
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    # 20/12/2026, 20-12-2026, 20.12.2026  (day first - Indian style)
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b"), "dmy"),
    # 20 December 2026, 20th Dec, 2026
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]{3,9})\.?,?\s+(\d{4})\b"), "d_mon_y"),
    # December 20, 2026
    (re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b"), "mon_d_y"),
]


def _mk(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def parse_date(text: str) -> Optional[date]:
    """Return the first valid date found in `text`, else None."""
    if not text:
        return None
    for rx, kind in _PATTERNS:
        for m in rx.finditer(text):
            a, b, c = m.groups()
            result = None
            if kind == "ymd":
                result = _mk(int(a), int(b), int(c))
            elif kind == "dmy":
                result = _mk(int(c), int(b), int(a))
            elif kind == "d_mon_y":
                mon = MONTHS.get(b[:3].lower())
                if mon:
                    result = _mk(int(c), mon, int(a))
            elif kind == "mon_d_y":
                mon = MONTHS.get(a[:3].lower())
                if mon:
                    result = _mk(int(c), mon, int(b))
            if result:
                return result
    return None
