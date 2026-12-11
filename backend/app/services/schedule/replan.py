"""Rearranges the rest of a day when it goes off track. Pure and deterministic.

The rules, in order:
- Sleep and fixed blocks never move.
- Missed important blocks and meals are fitted back in first.
- If everything no longer fits before bedtime, time comes out of leisure, then
  buffer blocks, then other medium blocks, and important work only as a last resort.
- High priority blocks may be shortened but are never dropped.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.services.schedule.time_engine import Occurrence

BUFFER = timedelta(minutes=5)  # breathing room after something that was moved up
SHORTEST = 15  # minutes; a block cut below this is dropped instead
FINISHED = ("completed", "partial", "skipped", "postponed")

_MEAL = re.compile(r"\b(breakfast|lunch|dinner|meal)\b", re.IGNORECASE)
_BUFFER_BLOCK = re.compile(r"\b(flex|flexible|buffer|free|break)\b", re.IGNORECASE)
_WAKE = re.compile(r"\bwake\b", re.IGNORECASE)

LEISURE, SPARE, MEDIUM, MEAL, IMPORTANT = range(5)
# Which blocks give up time, in order, and how much of their length they keep.
CUTS = ((LEISURE, 0.0), (SPARE, 0.0), (MEDIUM, 0.5), (MEAL, None), (MEDIUM, 0.0), (IMPORTANT, 0.5))


@dataclass(frozen=True)
class Planned:
    occurrence: Occurrence
    starts_at: datetime | None  # None: no longer on today's plan
    ends_at: datetime | None


@dataclass
class Plan:
    bedtime: datetime
    changes: list[Planned] = field(default_factory=list)
    unfit: list[Occurrence] = field(default_factory=list)  # important, but no room left


@dataclass(frozen=True)
class _Item:
    occurrence: Occurrence
    earliest: datetime
    order: tuple[datetime, datetime]
    rank: int
    missed: bool = False

    @property
    def minutes(self) -> int:
        return self.occurrence.duration_minutes


def _rank(o: Occurrence) -> int:
    if o.activity.priority == "high":
        return IMPORTANT
    if o.activity.category == "meals" or _MEAL.search(o.activity.name):
        return MEAL
    if o.activity.priority == "low":
        return LEISURE
    return SPARE if _BUFFER_BLOCK.search(o.activity.name) else MEDIUM


def _worth_recovering(o: Occurrence) -> bool:
    return _rank(o) >= MEAL and not _WAKE.search(o.activity.name)


def _round_up(moment: datetime) -> datetime:
    base = moment.replace(second=0, microsecond=0)
    if base < moment:
        base += timedelta(minutes=1)
    return base + timedelta(minutes=-base.minute % 5)


def replan(
    day: list[Occurrence],
    status: Callable[[Occurrence], str | None],
    now: datetime,
    end_of_day: datetime,
    *,
    lost: tuple[datetime, datetime] | None = None,  # time that did not go to plan
    later: Occurrence | None = None,  # to be done later today instead
    pinned: tuple[Occurrence, datetime] | None = None,  # to be done at this time
    delay: timedelta = timedelta(),  # push everything still ahead by this much
) -> Plan:
    """`day` is today's blocks as currently planned. All times are aware."""
    start = _round_up(now)
    bedtime = min(
        (o.starts_at for o in day if o.activity.category == "sleep" and o.starts_at > now),
        default=end_of_day,
    )
    plan = Plan(bedtime)
    chosen = {pinned[0] if pinned else None, later}

    busy: list[tuple[datetime, datetime]] = []
    items: list[_Item] = []
    for o in day:
        state = status(o)
        if o.activity.category == "sleep" or state in FINISHED or o in chosen:
            continue
        if o.activity.flexibility == "fixed" or state == "in_progress":
            if o.ends_at > start:
                busy.append((o.starts_at, o.ends_at))
        elif lost and o.starts_at < lost[1] and o.ends_at > lost[0] and o.starts_at < start:
            if _worth_recovering(o):
                items.append(_Item(o, start, (start, o.starts_at), _rank(o), missed=True))
        elif o.starts_at >= start:
            earliest = o.starts_at + delay
            items.append(_Item(o, earliest, (earliest, o.starts_at), _rank(o)))
        elif o.ends_at > start:
            busy.append((o.starts_at, o.ends_at))  # under way and unaffected

    if pinned:
        block, at = pinned
        until = at + timedelta(minutes=block.duration_minutes)
        busy.append((at, until))
        plan.changes.append(Planned(block, at, until))

    if later:
        # "Later" means after the next thing that would have followed it.
        floor = max(start, later.starts_at)
        following = min(
            (i.occurrence for i in items if not i.missed and i.occurrence.starts_at >= floor),
            key=lambda o: o.starts_at,
            default=None,
        )
        under_way = [end for begin, end in busy if begin <= start < end]
        after = max([floor, *under_way, *([following.ends_at] if following else [])])
        items.append(_Item(later, after, (after, later.starts_at), IMPORTANT, missed=True))

    items.sort(key=lambda i: i.order)
    minutes = [i.minutes for i in items]

    def layout() -> dict[int, tuple[datetime, datetime]]:
        cursor = start
        placed = {}
        for index, item in enumerate(items):
            if not minutes[index]:
                continue
            length = timedelta(minutes=minutes[index])
            at = max(cursor, item.earliest)
            for begin, end in sorted(busy):
                if at < end and at + length > begin:
                    at = end
            placed[index] = (at, at + length)
            cursor = at + length + (BUFFER if item.missed else timedelta())
        return placed

    def overflow() -> int:
        """Minutes by which the plan runs past bedtime."""
        latest = max((end for _, end in layout().values()), default=bedtime)
        return max(0, int((latest - bedtime).total_seconds() // 60))

    for rank, keep in CUTS:
        for index in reversed(range(len(items))):
            over = overflow()
            if not over:
                break
            if items[index].rank != rank:
                continue
            original, current = items[index].minutes, minutes[index]
            # In steps of five minutes, so nothing ends up starting at 21:42.
            floor = min(original, 30) if keep is None else int(original * keep) // 5 * 5
            if current <= floor:
                continue
            shorter = max(floor, current - (over + 4) // 5 * 5)
            if shorter < SHORTEST:
                shorter = 0 if floor == 0 else min(current, SHORTEST)
            minutes[index] = shorter
            if overflow() >= over:
                minutes[index] = current  # cutting this one would not help

    unfit: set[int] = set()
    while overflow():
        index = max(
            (i for i, (_, end) in layout().items() if end > bedtime),
            key=lambda i: items[i].order,
        )
        minutes[index] = 0
        if items[index].rank == IMPORTANT:
            unfit.add(index)

    placed = layout()
    for index, item in enumerate(items):
        o = item.occurrence
        if index in unfit:
            plan.unfit.append(o)
        elif index not in placed:
            # A missed block that does not fit is simply left where it was.
            if not item.missed:
                plan.changes.append(Planned(o, None, None))
        elif placed[index] != (o.starts_at, o.ends_at):
            plan.changes.append(Planned(o, *placed[index]))
    return plan
