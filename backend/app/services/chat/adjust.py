"""Changes today's plan on the user's behalf and says exactly what changed.

The reply here is written by code, not the model, so it cannot claim a change
that did not happen.
"""

from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ActivityEvent, ActivityLog
from app.services.activity import service as activity
from app.services.chat.commands import Command
from app.services.chat.context import FINISHED, Today
from app.services.chat.evidence import clock_mentions, upcoming_time
from app.services.chat.matching import find_occurrence, words
from app.services.schedule import plan as plan_store
from app.services.schedule.replan import Plan, replan
from app.services.schedule.time_engine import Move, Occurrence, day_bounds


@dataclass
class Result:
    reply: str
    actions: list[dict] = field(default_factory=list)


def rearrange(
    session: Session, user_id: int, today: Today, message_id: int | None, **how
) -> Result:
    """`how` is passed to replan: lost, later, pinned or delay."""
    _, end_of_day = day_bounds(today.state.today, today.tz)
    plan = replan(today.blocks(), today.status_of, today.state.now, end_of_day, **how)
    if not plan.changes:
        if plan.unfit:
            names = ", ".join(o.activity.name for o in plan.unfit)
            return Result(f"There is no room left today for {names}, so I haven't moved anything.")
        return Result("Your plan still works, so I haven't moved anything.")

    moves = [
        Move(
            p.occurrence.activity.activity_id, p.occurrence.activity.name, p.starts_at, p.ends_at
        )
        for p in plan.changes
    ]
    moved = sum(1 for p in plan.changes if p.starts_at)
    dropped = len(plan.changes) - moved
    summary = f"Today's plan: {moved} moved" + (f", {dropped} dropped" if dropped else "")
    change = plan_store.save_change(session, user_id, today.state.today, moves, summary, message_id)
    action = {"event_id": change.id, "summary": summary, "undone": False, "kind": "plan"}
    return Result(_describe(plan, today), [action])


def _describe(plan: Plan, today: Today) -> str:
    kept = sorted((p for p in plan.changes if p.starts_at), key=lambda p: p.starts_at)
    lines = ["I rearranged the rest of today:"]
    moved = {p.occurrence for p in plan.changes}
    lines.extend(
        f"• now–{today.clock(o.ends_at)} {o.activity.name}"
        for o in today.blocks()
        if o.starts_at <= today.state.now < o.ends_at
        and o not in moved
        and today.status_of(o) not in FINISHED
    )
    for p in kept:
        minutes = int((p.ends_at - p.starts_at).total_seconds() // 60)
        shorter = f" (only {minutes} min)" if minutes < p.occurrence.duration_minutes else ""
        times = f"{today.clock(p.starts_at)}–{today.clock(p.ends_at)}"
        lines.append(f"• {times} {p.occurrence.activity.name}{shorter}")
    dropped = [p.occurrence.activity.name for p in plan.changes if not p.starts_at]
    if dropped:
        lines.append(f"Dropped today to make room: {', '.join(dropped)}.")
    if plan.unfit:
        lines.append(f"No room left for: {', '.join(o.activity.name for o in plan.unfit)}.")
    if any(o.activity.category == "sleep" and o.starts_at == plan.bedtime for o in today.blocks()):
        lines.append(f"Sleep stays at {today.clock(plan.bedtime)}.")
    lines.append('Say "undo" if you want the old times back.')
    return "\n".join(lines)


def run_command(
    session: Session, user_id: int, command: Command, today: Today, message_id: int | None
) -> Result:
    now = today.state.now
    if command.kind == "next":
        return Result(what_next(today))
    if command.kind == "undo":
        return _undo(session, user_id, today, command.target)
    if command.kind == "reset":
        return _reset(session, user_id, today)
    if command.kind == "replan":
        lost = (today.lost_since(now), now)
        return rearrange(session, user_id, today, message_id, lost=lost)
    if command.kind == "delay":
        delay = timedelta(minutes=command.minutes)
        return rearrange(session, user_id, today, message_id, delay=delay)

    block = find_occurrence(command.target, command.target, today.blocks(), now, False)
    if block is None:
        return Result(
            f'I couldn\'t find "{command.target}" on today\'s schedule. Which activity is it?'
        )
    if command.kind == "later":
        return rearrange(session, user_id, today, message_id, later=block)
    if command.kind == "move":
        at = upcoming_time(clock_mentions(f"at {command.when}")[0], today.now)
        if at < today.now - timedelta(minutes=5):
            return Result("That time has already passed today. What time should I move it to?")
        return rearrange(session, user_id, today, message_id, pinned=(block, at))
    return _postpone(session, user_id, block, message_id)


def what_next(today: Today) -> str:
    first = today.suggestion()
    if first is None:
        return "Nothing is left on today's schedule."
    name = first.activity.name
    if first.starts_at <= today.state.now:
        lines = [f"Right now: {name}, until {today.clock(first.ends_at)}."]
    else:
        tomorrow = " tomorrow" if first.schedule_date > today.state.today else ""
        lines = [f"Next: {name} at {today.clock(first.starts_at)}{tomorrow}."]
    after = [
        o
        for o in today.blocks()
        if o.starts_at >= first.ends_at and today.status_of(o) not in FINISHED
    ][:3]
    if after:
        lines.append("After that:")
        lines.extend(f"• {today.clock(o.starts_at)} {o.activity.name}" for o in after)
    for skipped, times in today.weekly["skipped"].items():
        if times > 1:
            lines.append(f"You've skipped {skipped} {times} times this week. What gets in the way?")
            break
    return "\n".join(lines)


def _postpone(
    session: Session, user_id: int, block: Occurrence, message_id: int | None
) -> Result:
    name = block.activity.name
    summary = f"{name}: postponed"
    change = activity.Change(
        status="postponed",
        name=name,
        category=block.activity.category,
        schedule_date=block.schedule_date,
        schedule_activity_id=block.activity.activity_id,
        planned_start=block.starts_at,
        planned_end=block.ends_at,
    )
    event = activity.record(session, user_id, change, summary, "chat", message_id)
    return Result(
        f"Okay, {name} is off today. I can't add it to tomorrow yet, so keep it in mind.",
        [{"event_id": event.id, "summary": summary, "undone": False}],
    )


def _undo(session: Session, user_id: int, today: Today, target: str) -> Result:
    """With no target, takes back everything the latest message did."""
    day = today.state.today
    events = [
        e
        for e in session.scalars(
            select(ActivityEvent)
            .join(ActivityLog, ActivityEvent.activity_log_id == ActivityLog.id)
            .where(
                ActivityLog.user_id == user_id,
                ActivityLog.schedule_date >= day - timedelta(days=1),
                ActivityEvent.event_type != "undo",
            )
            .order_by(ActivityEvent.id)
        )
        if not e.payload.get("undone")
    ]
    changes = plan_store.changes_between(session, user_id, day, day)

    if target:
        wanted = words(target)
        picked_events = [e for e in events if wanted & words(e.payload["summary"])][-1:]
        about_plan = wanted & words("plan schedule rearrangement times change")
        picked_changes = changes[-1:] if about_plan and not picked_events else []
    else:
        ids = [e.payload.get("message_id") for e in events] + [c.message_id for c in changes]
        latest = max((i for i in ids if i), default=None)
        picked_events = [e for e in events if latest and e.payload.get("message_id") == latest]
        picked_changes = [c for c in changes if latest and c.message_id == latest]

    undone = []
    try:
        for change in reversed(picked_changes):
            plan_store.undo_change(session, user_id, change.id)
            undone.append("the new times")
        for event in reversed(picked_events):
            activity.undo(session, user_id, event.id)
            undone.append(event.payload["summary"])
    except activity.UndoError as exc:
        return Result(str(exc))
    if not undone:
        return Result("I couldn't find anything recent to undo.")
    return Result(f"Undone: {'; '.join(undone)}.")


def _reset(session: Session, user_id: int, today: Today) -> Result:
    day = today.state.today
    changes = plan_store.changes_between(session, user_id, day, day)
    if not changes:
        return Result("Today is already on your saved times.")
    for change in reversed(changes):
        plan_store.undo_change(session, user_id, change.id)
    return Result("Done. Today is back to your saved times.")
