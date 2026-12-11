"""Core schedule vocabulary. No web or database imports."""

import re
from datetime import date, time
from typing import Literal

from pydantic import BaseModel

CATEGORIES = (
    "sleep",
    "rest",
    "routine",
    "health",
    "meals",
    "learning",
    "project",
    "career",
    "work",
    "social",
    "leisure",
    "other",
)
PRIORITIES = ("low", "medium", "high")
FLEXIBILITIES = ("fixed", "flexible")
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKDAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

MAX_ACTIVITIES = 200


class ActivityDraft(BaseModel):
    """An activity that may still be wrong: parsed from a file or being edited."""

    name: str = ""
    category: str = "other"
    start_time: str = ""
    end_time: str = ""
    priority: str = "medium"
    flexibility: str = "flexible"
    recurrence: str = "daily"
    description: str = ""
    notes: str = ""


class Issue(BaseModel):
    row: int | None = None
    field: str | None = None
    severity: Literal["error", "warning"]
    message: str


def parse_hhmm(value: str) -> time | None:
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", value or "")
    if not match:
        return None
    hour, minute = int(match[1]), int(match[2])
    if hour > 23 or minute > 59:
        return None
    return time(hour, minute)


def format_hhmm(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def weekday_index(token: str) -> int | None:
    """"mon", "Monday", "tues" and "thurs" are weekdays; "money" is not."""
    token = token.strip().lower().rstrip(".")
    if len(token) < 3:
        return None
    for index, full in enumerate(WEEKDAY_NAMES):
        if full.startswith(token) or token == full + "s":
            return index
    return None


def normalize_recurrence(value: str) -> str | None:
    """Return the canonical form, or None if the text is not a recurrence."""
    text = " ".join((value or "").strip().lower().split())
    if text in ("", "daily", "everyday", "every day", "all", "all days"):
        return "daily"
    if text in ("weekdays", "weekday"):
        return "weekdays"
    if text in ("weekends", "weekend"):
        return "weekends"
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        pass

    days: set[int] = set()
    text = re.sub(r"\s*(?:-|–|—|\bto\b)\s*", "-", text)
    for token in re.split(r"[,/&;+\s]+|\band\b", text):
        if not token:
            continue
        ends = [weekday_index(part) for part in token.split("-")]
        if any(end is None for end in ends) or len(ends) > 2:
            return None
        if len(ends) == 1:
            days.add(ends[0])
        else:
            first, last = ends
            days.update((first + offset) % 7 for offset in range((last - first) % 7 + 1))
    return recurrence_from_days(days) if days else None


def recurrence_from_days(days: set[int]) -> str:
    if days == set(range(7)):
        return "daily"
    if days == set(range(5)):
        return "weekdays"
    if days == {5, 6}:
        return "weekends"
    return ",".join(WEEKDAYS[d] for d in sorted(days))


def recurrence_weekdays(recurrence: str) -> set[int]:
    """Weekdays a canonical recurrence falls on. A one-off date gives its weekday."""
    if recurrence == "daily":
        return set(range(7))
    if recurrence == "weekdays":
        return set(range(5))
    if recurrence == "weekends":
        return {5, 6}
    if recurrence[:1].isdigit():
        return {date.fromisoformat(recurrence).weekday()}
    return {WEEKDAYS.index(token) for token in recurrence.split(",")}


def occurs_on(recurrence: str, day: date) -> bool:
    if recurrence[:1].isdigit():
        return recurrence == day.isoformat()
    return day.weekday() in recurrence_weekdays(recurrence)
