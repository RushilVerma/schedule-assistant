"""Turns a recurring wall-clock schedule into concrete instants.

Every instant here is an aware UTC datetime. Python compares and subtracts two
datetimes that share a ZoneInfo by wall-clock reading, which is wrong across a
DST change, so local time is only used for input and display.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.services.schedule.domain import occurs_on

LOOKAHEAD_DAYS = 7


@dataclass(frozen=True)
class ActivitySpec:
    activity_id: int
    name: str
    category: str
    start: time
    end: time
    priority: str
    flexibility: str
    recurrence: str
    description: str = ""
    notes: str = ""


@dataclass(frozen=True)
class Occurrence:
    activity: ActivitySpec
    schedule_date: date  # the date it starts on, which is the day it belongs to
    starts_at: datetime
    ends_at: datetime
    moved_from: datetime | None = None  # the planned start, if the day was rearranged

    @property
    def crosses_midnight(self) -> bool:
        return self.activity.end <= self.activity.start

    @property
    def duration_minutes(self) -> int:
        return minutes_between(self.starts_at, self.ends_at)

    def status(self, now: datetime) -> str:
        if now >= self.ends_at:
            return "past"
        if now >= self.starts_at:
            return "current"
        return "upcoming"


@dataclass(frozen=True)
class Move:
    """A block given a different time on one date. No start means it is off that day."""

    activity_id: int
    name: str
    starts_at: datetime | None
    ends_at: datetime | None


Moves = Mapping[date, list[Move]]  # in the order they were made


@dataclass(frozen=True)
class Snapshot:
    now: datetime
    today: date
    day: list[Occurrence]
    current: list[Occurrence]
    next: Occurrence | None
    planned_minutes: int
    elapsed_minutes: int

    @property
    def remaining_minutes(self) -> int:
        return self.planned_minutes - self.elapsed_minutes


def minutes_between(start: datetime, end: datetime) -> int:
    return int((end - start).total_seconds() // 60)


def localize(day: date, wall: time, tz: ZoneInfo) -> datetime:
    """Wall-clock time on a date to a UTC instant.

    A time skipped by DST lands after the jump; a repeated time means the first one.
    """
    return datetime.combine(day, wall, tzinfo=tz).astimezone(timezone.utc)


def _apply(occurrences: list[Occurrence], moves: list[Move]) -> list[Occurrence]:
    found = list(occurrences)
    for move in moves:
        # By id, falling back to name so a move survives saving a new schedule version.
        matches = [i for i, o in enumerate(found) if o.activity.activity_id == move.activity_id]
        matches = matches or [i for i, o in enumerate(found) if o.activity.name == move.name]
        if not matches:
            continue
        old = found[matches[0]]
        if move.starts_at is None:
            del found[matches[0]]
        else:
            found[matches[0]] = replace(
                old,
                starts_at=move.starts_at,
                ends_at=move.ends_at,
                moved_from=old.moved_from or old.starts_at,
            )
    return found


def occurrences_on(
    activities: Iterable[ActivitySpec], day: date, tz: ZoneInfo, moves: Moves | None = None
) -> list[Occurrence]:
    """Occurrences that start on `day`, as currently planned."""
    found = []
    for activity in activities:
        if not occurs_on(activity.recurrence, day):
            continue
        end_day = day + timedelta(days=1) if activity.end <= activity.start else day
        starts_at = localize(day, activity.start, tz)
        ends_at = max(localize(end_day, activity.end, tz), starts_at)
        found.append(Occurrence(activity, day, starts_at, ends_at))
    if moves:
        found = _apply(found, moves.get(day, []))
    return sorted(found, key=lambda o: (o.starts_at, o.ends_at, o.activity.activity_id))


def day_bounds(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    return localize(day, time.min, tz), localize(day + timedelta(days=1), time.min, tz)


def day_view(
    activities: list[ActivitySpec], day: date, tz: ZoneInfo, moves: Moves | None = None
) -> list[Occurrence]:
    """Everything that touches `day`, including last night's spill past midnight."""
    day_start, _ = day_bounds(day, tz)
    yesterday = occurrences_on(activities, day - timedelta(days=1), tz, moves)
    carried = [o for o in yesterday if o.ends_at > day_start]
    return carried + occurrences_on(activities, day, tz, moves)


def covered_minutes(occurrences: Iterable[Occurrence], start: datetime, end: datetime) -> int:
    """Minutes inside [start, end) covered by at least one occurrence. Overlaps count once."""
    total = timedelta()
    reached = start
    for o in sorted(occurrences, key=lambda o: o.starts_at):
        lower = max(o.starts_at, reached)
        upper = min(o.ends_at, end)
        if upper > lower:
            total += upper - lower
            reached = upper
    return int(total.total_seconds() // 60)


def snapshot(
    activities: list[ActivitySpec], now: datetime, tz: ZoneInfo, moves: Moves | None = None
) -> Snapshot:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    now = now.astimezone(timezone.utc)
    today = now.astimezone(tz).date()
    day = day_view(activities, today, tz, moves)
    day_start, day_end = day_bounds(today, tz)

    upcoming = (
        o
        for offset in range(LOOKAHEAD_DAYS + 1)
        for o in occurrences_on(activities, today + timedelta(days=offset), tz, moves)
        if o.starts_at > now
    )

    return Snapshot(
        now=now,
        today=today,
        day=day,
        current=[o for o in day if o.status(now) == "current"],
        next=next(upcoming, None),
        planned_minutes=covered_minutes(day, day_start, day_end),
        elapsed_minutes=covered_minutes(day, day_start, min(now, day_end)),
    )
