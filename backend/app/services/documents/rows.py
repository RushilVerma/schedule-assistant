"""Understands tabular schedules, and fills in what a file leaves out.

Two layouts are supported:
  list: one activity per row, with a header (Activity, Start, End ...)
  grid: a Time column plus one column per weekday
"""

import re
from dataclasses import dataclass, field
from datetime import time

from app.services.documents.time_text import parse_duration_minutes, parse_time, parse_time_range
from app.services.schedule.domain import (
    CATEGORIES,
    ActivityDraft,
    Issue,
    format_hhmm,
    normalize_recurrence,
    recurrence_from_days,
    weekday_index,
)

HEADER_ALIASES = {
    "name": ("activity", "activity name", "task", "name", "title", "event", "what"),
    "start": ("start", "start time", "from", "begin", "starts"),
    "end": ("end", "end time", "to", "finish", "ends", "until"),
    "time": ("time", "time slot", "slot", "timing", "timings", "hours", "time range"),
    "duration": ("duration", "length", "minutes", "mins"),
    "category": ("category", "type", "tag"),
    "priority": ("priority", "importance"),
    "flexibility": ("flexibility", "flexible"),
    "recurrence": ("recurrence", "days", "repeat", "frequency", "day"),
    "description": ("description", "details"),
    "notes": ("notes", "note", "comments", "comment", "remarks"),
}

# First match wins, so more specific categories come first.
CATEGORY_KEYWORDS = (
    ("sleep", r"sleep|bed ?time|go to bed|lights out|nap"),
    ("meals", r"breakfast|brunch|lunch|dinner|supper|snack|meal"),
    ("health", r"gym|work ?out|exercise|run|running|jog(?:ging)?|walk|yoga|meditat\w*|stretch\w*"),
    ("project", r"project|build(?:ing)?"),
    ("career", r"jobs?|applications?|resume|interview\w*|networking|linkedin|career"),
    (
        "learning",
        r"stud(?:y|ying)|leet ?code|dsa|hld|lld|cod(?:e|ing)|learn\w*|course|read(?:ing)?|"
        r"revision|practice|lecture|class|cuda|system design",
    ),
    ("leisure", r"gam(?:e|es|ing)|valorant|movie|netflix|youtube|break|relax\w*|leisure|free time|tv"),
    ("routine", r"wake|shower|bath|get ready|commute|travel|routine|freshen\w*|wind ?down"),
    ("work", r"work|office|meetings?|stand ?up"),
)

# Other names people give the same categories.
CATEGORY_ALIASES = {
    "build": "project",
    "fun": "leisure",
    "study": "learning",
    "fitness": "health",
    "exercise": "health",
    "food": "meals",
}

CATEGORY_DEFAULTS = {
    "sleep": ("high", "fixed"),
    "health": ("high", "flexible"),
    "learning": ("high", "flexible"),
    "project": ("high", "flexible"),
    "career": ("high", "flexible"),
    "work": ("high", "fixed"),
    "leisure": ("low", "flexible"),
}

DEFAULT_LENGTH_MINUTES = 30


@dataclass
class Entry:
    """One activity as read from the file; `end` may still be unknown."""

    name: str
    start: time | None
    end: time | None
    recurrence: str = "daily"
    category: str = ""
    priority: str = ""
    flexibility: str = ""
    description: str = ""
    notes: str = ""
    problems: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class ParsedRows:
    entries: list[Entry] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _header_key(cell: str) -> str:
    return " ".join(re.sub(r"\(.*?\)|[_*:]", " ", cell.lower()).split())


def _column_map(row: list[str]) -> dict[str, int]:
    columns: dict[str, int] = {}
    for index, cell in enumerate(row):
        key = _header_key(cell)
        for field_name, aliases in HEADER_ALIASES.items():
            if key in aliases and field_name not in columns:
                columns[field_name] = index
    return columns


def _day_columns(row: list[str]) -> dict[int, int]:
    return {
        index: day
        for index, cell in enumerate(row)
        if (day := weekday_index(_header_key(cell))) is not None
    }


def _find_header(table: list[list[str]]):
    for index, row in enumerate(table[:15]):
        columns = _column_map(row)
        days = _day_columns(row)
        if len(days) >= 2 and ("time" in columns or "start" in columns):
            return index, "grid", columns, days
        if "name" in columns and ("start" in columns or "time" in columns):
            return index, "list", columns, days
    return None


def parse_tables(tables: list[list[list[str]]]) -> ParsedRows:
    """Parse several tables, letting a headerless continuation page reuse the last header."""
    result = ParsedRows()
    previous = None
    for table in tables:
        header = _find_header(table)
        if header:
            index, layout, columns, days = header
            body = table[index + 1 :]
            previous = (layout, columns, days, len(table[index]))
        elif previous and table and len(table[0]) == previous[3]:
            layout, columns, days, _ = previous
            body = table
        else:
            continue
        if layout == "list":
            result.entries.extend(_parse_list(body, columns))
        else:
            result.entries.extend(_parse_grid(body, columns, days))
    return result


def _parse_list(rows: list[list[str]], columns: dict[str, int]) -> list[Entry]:
    entries = []
    for row in rows:

        def cell(key: str, row: list[str] = row) -> str:
            index = columns.get(key)
            return row[index].strip() if index is not None and index < len(row) else ""

        name, time_text = cell("name"), cell("time") or cell("start")
        if not name and not time_text:
            continue

        start = end = None
        span = parse_time_range(time_text)
        if span:
            start, end = span
        elif time_text:
            start = parse_time(time_text, allow_bare_hour=True)
        if cell("end"):
            end = parse_time(cell("end"), allow_bare_hour=True)

        entry = Entry(name=name, start=start, end=end)
        if time_text and start is None:
            entry.problems.append(("start_time", f"Could not read the time '{time_text}'."))
        if cell("end") and end is None:
            entry.problems.append(("end_time", f"Could not read the time '{cell('end')}'."))
        if start and end is None and (minutes := parse_duration_minutes(cell("duration"))):
            total = (start.hour * 60 + start.minute + minutes) % (24 * 60)
            entry.end = time(total // 60, total % 60)

        if cell("recurrence"):
            recurrence = normalize_recurrence(cell("recurrence"))
            if recurrence is None:
                message = f"Did not understand days '{cell('recurrence')}', so it is set to daily."
                entry.problems.append(("recurrence", message))
            else:
                entry.recurrence = recurrence

        entry.category = cell("category").lower()
        entry.priority = _normalize_priority(cell("priority"))
        entry.flexibility = _normalize_flexibility(cell("flexibility"))
        entry.description = cell("description")
        entry.notes = cell("notes")
        entries.append(entry)
    return entries


def _parse_grid(
    rows: list[list[str]], columns: dict[str, int], days: dict[int, int]
) -> list[Entry]:
    time_column = columns.get("time", columns.get("start"))
    end_column = columns.get("end")
    slots = []
    for row in rows:
        if time_column >= len(row):
            continue
        span = parse_time_range(row[time_column])
        if span is None:
            continue
        start, end = span
        if end_column is not None and end_column < len(row):
            end = parse_time(row[end_column], allow_bare_hour=True) or end
        slots.append((start, end, row))

    # A slot without an end runs until the next slot begins.
    merged: dict[tuple[str, time, time | None], set[int]] = {}
    names: dict[tuple[str, time, time | None], str] = {}
    for position, (start, end, row) in enumerate(slots):
        if end is None and position + 1 < len(slots):
            end = slots[position + 1][0]
        for index, day in days.items():
            name = row[index].strip() if index < len(row) else ""
            if name in ("", "-", "–", "—"):
                continue
            key = (name.lower(), start, end)
            merged.setdefault(key, set()).add(day)
            names.setdefault(key, name)

    return [
        Entry(name=names[key], start=key[1], end=key[2], recurrence=recurrence_from_days(found))
        for key, found in merged.items()
    ]


def _normalize_priority(text: str) -> str:
    text = text.strip().lower()
    for priority, words in (
        ("high", ("high", "h", "1", "p1", "critical", "important")),
        ("medium", ("medium", "med", "m", "2", "p2", "normal")),
        ("low", ("low", "l", "3", "p3", "optional")),
    ):
        if text in words:
            return priority
    return ""


def _normalize_flexibility(text: str) -> str:
    text = text.strip().lower()
    if text in ("fixed", "no", "false", "strict"):
        return "fixed"
    if text in ("flexible", "yes", "true", "movable"):
        return "flexible"
    return ""


def guess_category(name: str) -> str:
    lowered = name.lower()
    for category, pattern in CATEGORY_KEYWORDS:
        if re.search(rf"\b(?:{pattern})\b", lowered):
            return category
    return "other"


def resolve_category(stated: str, name: str) -> tuple[str, str | None]:
    """The category to use, plus a warning if the file's own category could not be kept."""
    guessed = guess_category(name)
    if not stated:
        return guessed, None
    category = CATEGORY_ALIASES.get(stated, stated)
    # Sleep is protected more strictly than other rest, so keep it separate.
    if category == "rest" and guessed == "sleep":
        return "sleep", None
    if category in CATEGORIES:
        return category, None
    return guessed, f"Unknown category '{stated}', so it is set to '{guessed}'."


def finalize(parsed: ParsedRows) -> tuple[list[ActivityDraft], list[Issue]]:
    """Fill defaults, infer missing end times, and report every inference."""
    drafts: list[ActivityDraft] = []
    issues: list[Issue] = []

    for row, entry in enumerate(parsed.entries):
        category, warning = resolve_category(entry.category, entry.name)
        if warning:
            issues.append(Issue(row=row, field="category", severity="warning", message=warning))
        priority, flexibility = CATEGORY_DEFAULTS.get(category, ("medium", "flexible"))

        for field_name, message in entry.problems:
            issues.append(Issue(row=row, field=field_name, severity="warning", message=message))

        end = entry.end
        if end is None and entry.start is not None:
            end, reason = _infer_end(entry, category, parsed.entries)
            message = f"No end time in the file; set to {format_hhmm(end)} ({reason})."
            issues.append(Issue(row=row, field="end_time", severity="warning", message=message))

        drafts.append(
            ActivityDraft(
                name=entry.name[:200],
                category=category,
                start_time=format_hhmm(entry.start) if entry.start is not None else "",
                end_time=format_hhmm(end) if end is not None else "",
                priority=entry.priority or priority,
                flexibility=entry.flexibility or flexibility,
                recurrence=entry.recurrence,
                description=entry.description,
                notes=entry.notes,
            )
        )
    return drafts, issues


def _infer_end(entry: Entry, category: str, entries: list[Entry]) -> tuple[time, str]:
    same_days = sorted(
        e.start for e in entries if e.recurrence == entry.recurrence and e.start is not None
    )
    later = [start for start in same_days if start > entry.start]
    if later:
        return later[0], "when the next activity starts"
    if category == "sleep" and same_days and same_days[0] < entry.start:
        return same_days[0], "when the first activity starts"
    total = (entry.start.hour * 60 + entry.start.minute + DEFAULT_LENGTH_MINUTES) % (24 * 60)
    return time(total // 60, total % 60), f"{DEFAULT_LENGTH_MINUTES} minutes"
