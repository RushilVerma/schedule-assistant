"""Understands plain text schedules: "07:00 Wake up" or "Gym 07:15 - 08:30"."""

import re

from app.services.documents.rows import Entry, ParsedRows
from app.services.documents.time_text import parse_time_range

# Requires minutes or AM/PM so that "2 problems" is not read as a time.
_CLOCK = r"\d{1,2}(?:[:.][0-5]\d(?:\s*[ap]\.?m\.?)?|\s*[ap]\.?m\.?)"
_JOIN = r"\s*(?:-|–|—|\bto\b|\buntil\b)\s*"

_TIME_FIRST = re.compile(
    rf"^[•*·\-\s]*(?P<when>{_CLOCK}(?:{_JOIN}{_CLOCK})?)(?![\w:])\s*[-–—:|]?\s*(?P<name>\S.*)$",
    re.IGNORECASE,
)
_NAME_FIRST = re.compile(
    rf"^[•*·\-\s]*(?P<name>.+?)\s*[-–—:|]?\s+(?P<when>{_CLOCK}{_JOIN}{_CLOCK})$",
    re.IGNORECASE,
)


def parse_lines(lines: list[str]) -> ParsedRows:
    result = ParsedRows()
    skipped = []
    for line in lines:
        match = _TIME_FIRST.match(line) or _NAME_FIRST.match(line)
        span = parse_time_range(match["when"]) if match else None
        if span is None:
            skipped.append(line)
            continue
        name = match["name"].strip(" -–—|:")
        result.entries.append(Entry(name=name, start=span[0], end=span[1]))

    if result.entries and skipped:
        examples = "; ".join(f"'{line[:60]}'" for line in skipped[:4])
        result.notes.append(f"Skipped {len(skipped)} line(s) without a time: {examples}")
    return result
