"""Reads the ways people write times and durations."""

import re
from datetime import time

_TIME = re.compile(
    r"(?P<h>\d{1,2})(?:\s*[:.h]\s*(?P<m>[0-5]\d))?(?::[0-5]\d)?\s*(?P<ap>[ap]\.?\s*m\.?)?",
    re.IGNORECASE,
)
_RANGE_SEPARATOR = re.compile(r"\s*(?:-|–|—|−|~|\bto\b|\buntil\b)\s*", re.IGNORECASE)


def parse_time(text: str, allow_bare_hour: bool = False) -> time | None:
    """"7:00", "7 AM", "19.30", "noon". A lone number counts only when allowed."""
    text = (text or "").strip().lower()
    if text in ("noon", "midday"):
        return time(12, 0)
    if text == "midnight":
        return time(0, 0)
    match = _TIME.fullmatch(text)
    if not match:
        return None
    hour, minute, meridiem = int(match["h"]), int(match["m"] or 0), match["ap"]
    if not match["m"] and not meridiem and not allow_bare_hour:
        return None
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem.startswith("p") else 0)
    elif hour == 24 and minute == 0:
        hour = 0
    return time(hour, minute) if hour <= 23 else None


def parse_time_range(text: str) -> tuple[time, time | None] | None:
    """A single time, or "start - end". In "7 - 8:30 PM" the PM applies to both."""
    parts = _RANGE_SEPARATOR.split((text or "").strip(), maxsplit=1)
    if len(parts) == 1:
        start = parse_time(parts[0])
        return None if start is None else (start, None)

    first, second = parts
    end = parse_time(second, allow_bare_hour=True)
    start = parse_time(first, allow_bare_hour=True)
    if start is None or end is None:
        return None

    meridiem = re.search(r"([ap])\.?\s*m\.?$", second.strip(), re.IGNORECASE)
    if meridiem and not re.search(r"[ap]\.?\s*m\.?$", first.strip(), re.IGNORECASE):
        same = parse_time(f"{first} {meridiem[1]}m", allow_bare_hour=True)
        other_letter = "a" if meridiem[1].lower() == "p" else "p"
        other = parse_time(f"{first} {other_letter}m", allow_bare_hour=True)
        if same is not None:
            # "11 - 1 PM" starts in the morning.
            start = same if same < end or other is None or other >= end else other
    return start, end


def parse_duration_minutes(text: str) -> int | None:
    """"45", "45 min", "1.5 hours", "1h 30m"."""
    text = (text or "").strip().lower()
    if not text:
        return None
    if re.fullmatch(r"\d{1,4}", text):
        minutes = int(text)
    else:
        match = re.fullmatch(
            r"(?:(?P<h>\d+(?:\.\d+)?)\s*h(?:ours?|rs?)?)?\s*"
            r"(?:(?P<m>\d+)\s*m(?:in(?:ute)?s?)?)?",
            text,
        )
        if not match or not (match["h"] or match["m"]):
            return None
        minutes = round(float(match["h"] or 0) * 60) + int(match["m"] or 0)
    return minutes if 0 < minutes < 24 * 60 else None
