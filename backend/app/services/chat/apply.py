"""Decides what a validated interpretation is allowed to record.

It records what the user reported, and notes when that means today's plan needs
rearranging. It never edits the saved schedule or deletes history.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.services.activity import service as activity
from app.services.chat.commands import wants_replan
from app.services.chat.context import Today
from app.services.chat.evidence import (
    clock_mentions,
    stated_duration,
    stated_percentage,
    stated_time,
    upcoming_time,
)
from app.services.chat.matching import find_occurrence, not_that_block, words
from app.services.chat.understand import Interpretation, Update
from app.services.schedule.time_engine import Occurrence, day_bounds

STATUS_FOR_INTENT = {
    "start_activity": "in_progress",
    "complete_activity": "completed",
    "partial_activity": "partial",
    "skip_activity": "skipped",
    "postpone_activity": "postponed",
    "log_achievement": "completed",
    "add_activity": "completed",
}
HAPPENED = ("in_progress", "completed", "partial")
CONFIDENCE_FLOOR = 0.4
LATE_WAKE = timedelta(minutes=15)

# Small models sometimes read "applied to all of them" as only starting.
_STARTING = re.compile(
    r"\b(?:start\w*|begin\w*|began|about to|going to|gonna|heading|now|working on"
    r"|i(?:'?m| am) \w+ing)\b",
    re.IGNORECASE,
)
_FINISHING = re.compile(
    r"\b(?:done|finished|completed|applied|submitted|solved|did|sent|attended|cleared)\b",
    re.IGNORECASE,
)
_GAMING = re.compile(r"\b(?:valo|valorant|game|games|gaming)\b", re.IGNORECASE)
_REFERS_BACK = re.compile(r"\b(?:it|that|them|those|this|all)\b", re.IGNORECASE)


@dataclass
class Outcome:
    actions: list[dict] = field(default_factory=list)
    question: str | None = None
    # What today's plan needs as a result, if anything.
    lost: tuple[datetime, datetime] | None = None
    later: Occurrence | None = None
    pinned: tuple[Occurrence, datetime] | None = None
    replan: bool = False  # the user asked for it


def apply_updates(
    session: Session,
    user_id: int,
    message: str,
    interpretation: Interpretation,
    today: Today,
    message_id: int | None,
) -> Outcome:
    outcome = Outcome()
    loggable = [u for u in interpretation.updates if u.intent in STATUS_FOR_INTENT]
    for update in interpretation.updates:
        if update.intent == "reschedule":
            _reschedule(message, update, today, outcome)
    outcome.replan = outcome.replan or wants_replan(message)
    if not interpretation.updates:
        outcome.question = interpretation.clarification

    seen: set[tuple] = set()
    for update in loggable:
        _apply_one(session, user_id, message, update, today, message_id, len(loggable), outcome, seen)
    return outcome


def _reschedule(message: str, update: Update, today: Today, outcome: Outcome) -> None:
    block = None
    if update.activity_name:
        block = find_occurrence(
            update.activity_name, message, today.blocks(), today.state.now, False
        )
    times = clock_mentions(message)
    if block and times:
        outcome.pinned = (block, upcoming_time(times[-1], today.now))
    elif block:
        outcome.later = block
    else:
        outcome.replan = True


def _read_status(update: Update, message: str) -> str:
    status = STATUS_FOR_INTENT[update.intent]
    if status == "in_progress" and _FINISHING.search(message) and not _STARTING.search(message):
        return "completed"
    return status


def _last_mentioned(today: Today) -> str:
    """What "it" most likely means: the latest thing recorded today."""
    logs = [log for log in today.logs if log.schedule_date == today.state.today]
    return max(logs, key=lambda log: log.updated_at).name if logs else ""


def _apply_one(
    session: Session,
    user_id: int,
    message: str,
    update: Update,
    today: Today,
    message_id: int | None,
    total: int,
    outcome: Outcome,
    seen: set[tuple],
) -> None:
    status = _read_status(update, message)
    if update.confidence < CONFIDENCE_FLOOR or update.requires_confirmation:
        subject = update.activity_name or "that"
        label = activity.STATUS_LABELS[status]
        outcome.question = outcome.question or f"Just to check: should I mark {subject} as {label}?"
        return

    happened = status in HAPPENED
    only = total == 1
    wanted = update.activity_name
    if not wanted and _REFERS_BACK.search(message):
        wanted = _last_mentioned(today)
    occurrence = find_occurrence(wanted, message, today.state.day, today.state.now, happened)
    rejected = False
    if occurrence and happened:
        said = stated_time(message, update.event_time, only, today.now, None)
        if not_that_block(occurrence, message, said, today.state.now):
            occurrence, rejected = None, True
    if occurrence is None and not rejected and (not happened or not wanted):
        outcome.question = outcome.question or "Which activity on today's schedule do you mean?"
        return

    if status == "postponed" and "tomorrow" not in message.lower():
        if occurrence.schedule_date == today.state.today:
            outcome.later = occurrence  # moved, not recorded: it is still going to happen
            return

    if occurrence:
        name, category = occurrence.activity.name, occurrence.activity.category
        schedule_date = occurrence.schedule_date
        activity_id = occurrence.activity.activity_id
    else:
        name, category = wanted, update.category
        # Not accepted as a scheduled block, so do not label it with that block's name.
        if rejected or any(o.activity.name == name for o in today.state.day):
            gaming = _GAMING.search(message)
            name = "Gaming" if gaming else message[:60]
            category = "leisure" if gaming else category
        if status == "partial":
            status = "completed"  # there was no plan for it to be part of
        schedule_date, activity_id = today.state.today, None

    key = (schedule_date, activity_id or name.lower(), status)
    if key in seen:
        return
    seen.add(key)

    label = activity.STATUS_LABELS[status]
    near = occurrence.starts_at.astimezone(today.tz) if occurrence else None
    when = (
        stated_time(message, update.event_time, only, today.now, near) if happened else None
    )
    duration = stated_duration(message, update.duration_minutes, only) if happened else None
    percentage = (
        stated_percentage(message, update.completion_percentage) if status == "partial" else None
    )
    notes = update.notes
    if any(number not in message for number in re.findall(r"\d+", notes)):
        notes = ""  # it contains a figure the user never gave
    if update.intent == "log_achievement" and not notes:
        notes = message[:200]

    # "I woke up at 9" gives the start; for anything else a finish time is the end.
    is_start = status == "in_progress" or "wake" in words(name)
    change = activity.Change(
        status=status,
        name=name,
        category=category,
        schedule_date=schedule_date,
        schedule_activity_id=activity_id,
        planned_start=occurrence.starts_at if occurrence else None,
        planned_end=occurrence.ends_at if occurrence else None,
        actual_start=when if is_start else None,
        actual_end=None if is_start else when,
        duration_minutes=duration,
        completion_percentage=percentage,
        notes=notes,
    )
    summary = f"{name}: {label}"
    if when:
        summary += f" at {when:%H:%M}"
    if duration:
        summary += f" ({duration} min)"
    if percentage is not None:
        summary += f", {percentage}%"

    event = activity.record(session, user_id, change, summary, "chat", message_id)
    outcome.actions.append({"event_id": event.id, "summary": summary, "undone": False})
    if happened and "yesterday" not in message.lower():
        _note_lost_time(outcome, today, occurrence, name, status, when, duration)


def _note_lost_time(
    outcome: Outcome,
    today: Today,
    occurrence: Occurrence | None,
    name: str,
    status: str,
    when: datetime | None,
    duration: int | None,
) -> None:
    """Waking late, or time spent off the schedule, pushes other things out."""
    if occurrence:
        if "wake" in words(name) and when and when > occurrence.ends_at + LATE_WAKE:
            start_of_day, _ = day_bounds(today.state.today, today.tz)
            outcome.lost = (start_of_day, when)
    elif status != "in_progress":
        until = when or (today.now if duration else None)
        if until:
            since = until - timedelta(minutes=duration) if duration else today.lost_since(until)
            outcome.lost = (since, until)
