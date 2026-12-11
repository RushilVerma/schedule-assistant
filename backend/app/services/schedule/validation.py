"""Checks a draft schedule. Errors block saving; warnings are shown and allowed."""

from datetime import date

from app.services.schedule.domain import (
    CATEGORIES,
    FLEXIBILITIES,
    MAX_ACTIVITIES,
    PRIORITIES,
    ActivityDraft,
    Issue,
    format_hhmm,
    normalize_recurrence,
    parse_hhmm,
    recurrence_weekdays,
)

DAY = 24 * 60
WEEK = 7 * DAY
LONG_ACTIVITY_MINUTES = 16 * 60


def validate_drafts(drafts: list[ActivityDraft]) -> list[Issue]:
    if not drafts:
        return [Issue(severity="error", message="Add at least one activity.")]
    if len(drafts) > MAX_ACTIVITIES:
        message = f"A schedule can hold at most {MAX_ACTIVITIES} activities."
        return [Issue(severity="error", message=message)]

    issues: list[Issue] = []
    timed: list[tuple[int, ActivityDraft, str, list[tuple[int, int]]]] = []

    for row, draft in enumerate(drafts):

        def error(field: str, message: str, row: int = row) -> None:
            issues.append(Issue(row=row, field=field, severity="error", message=message))

        if not draft.name.strip():
            error("name", "Name is required.")
        elif len(draft.name) > 200:
            error("name", "Name is longer than 200 characters.")
        if len(draft.description) > 2000 or len(draft.notes) > 2000:
            error("notes", "Description and notes are limited to 2000 characters.")
        if draft.category not in CATEGORIES:
            error("category", f"Unknown category '{draft.category}'.")
        if draft.priority not in PRIORITIES:
            error("priority", "Priority must be low, medium or high.")
        if draft.flexibility not in FLEXIBILITIES:
            error("flexibility", "Flexibility must be fixed or flexible.")

        recurrence = normalize_recurrence(draft.recurrence)
        if recurrence is None:
            error("recurrence", "Use daily, weekdays, weekends, mon,wed,fri or a date.")

        start, end = parse_hhmm(draft.start_time), parse_hhmm(draft.end_time)
        if start is None:
            error("start_time", "Start time is required (HH:MM).")
        if end is None:
            error("end_time", "End time is required (HH:MM).")
        if start is None or end is None:
            continue
        if start == end:
            error("end_time", "Start and end are the same time.")
            continue

        start_min = start.hour * 60 + start.minute
        length = (end.hour * 60 + end.minute - start_min) % DAY
        if length > LONG_ACTIVITY_MINUTES:
            message = f"Lasts {length // 60} hours. Check AM/PM."
            issues.append(Issue(row=row, field="end_time", severity="warning", message=message))
        if recurrence is not None:
            spans = [
                (day * DAY + start_min, day * DAY + start_min + length)
                for day in recurrence_weekdays(recurrence)
            ]
            timed.append((row, draft, recurrence, spans))

    issues.extend(_overlaps(timed))
    return issues


def _overlaps(timed) -> list[Issue]:
    """Compare activities on a circular week so Sunday night meets Monday morning."""
    found = []
    for index, (row, _, recurrence, spans) in enumerate(timed):
        for _, other, other_recurrence, other_spans in timed[:index]:
            if _different_dates(recurrence, other_recurrence):
                continue
            if any(
                a_start < b_end + shift and b_start + shift < a_end
                for a_start, a_end in spans
                for b_start, b_end in other_spans
                for shift in (-WEEK, 0, WEEK)
            ):
                start, end = parse_hhmm(other.start_time), parse_hhmm(other.end_time)
                when = f"{format_hhmm(start)}–{format_hhmm(end)}"
                message = f"Overlaps with '{other.name}' ({when})."
                found.append(
                    Issue(row=row, field="start_time", severity="warning", message=message)
                )
                break
    return found


def _different_dates(a: str, b: str) -> bool:
    """Two one-off entries more than a day apart can never collide."""
    if not (a[:1].isdigit() and b[:1].isdigit()):
        return False
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days) > 1


def has_errors(issues: list[Issue]) -> bool:
    return any(issue.severity == "error" for issue in issues)
