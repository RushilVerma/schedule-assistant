"""The facts about today, rebuilt for every message so they are never stale."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import ActivityLog
from app.services.activity import service as activity
from app.services.schedule import plan as plan_store
from app.services.schedule import repository
from app.services.schedule.time_engine import Occurrence, Snapshot, day_view, snapshot

FINISHED = ("completed", "partial", "skipped", "postponed")
LOOKBACK = timedelta(hours=3)


@dataclass
class Today:
    now: datetime  # local
    tz: ZoneInfo
    state: Snapshot
    logs: list[ActivityLog]  # today and yesterday
    weekly: dict[str, dict[str, int]]
    saved: list[Occurrence]  # today as saved, before any rearranging
    left_out: list[str]  # taken off today's plan

    def blocks(self) -> list[Occurrence]:
        """The blocks that start today, as currently planned."""
        return [o for o in self.state.day if o.schedule_date == self.state.today]

    def lost_since(self, until: datetime) -> datetime:
        """Where lost time probably began: after the last thing done, at most a few hours."""
        done = [
            o.ends_at
            for o in self.blocks()
            if self.status_of(o) in ("completed", "partial") and o.ends_at <= until
        ]
        return max([until - LOOKBACK, *done])

    def log_for(self, o: Occurrence) -> ActivityLog | None:
        return activity.find_log(self.logs, o.schedule_date, o.activity.activity_id, o.activity.name)

    def status_of(self, o: Occurrence) -> str | None:
        log = self.log_for(o)
        return log.status if log else None

    def clock(self, instant: datetime) -> str:
        return instant.astimezone(self.tz).strftime("%H:%M")

    def suggestion(self) -> Occurrence | None:
        """What to do now: the current block if still open, else the next open one."""
        open_now = [o for o in self.state.current if self.status_of(o) not in FINISHED]
        if open_now:
            return open_now[0]
        later = (
            o
            for o in self.state.day
            if o.starts_at > self.state.now and self.status_of(o) not in FINISHED
        )
        return next(later, self.state.next)


def load_today(session: Session, user_id: int, now_utc: datetime, tz: ZoneInfo) -> Today:
    specs = repository.active_specs(session, user_id)
    local_today = now_utc.astimezone(tz).date()
    moves = plan_store.moves_around(session, user_id, local_today)
    state = snapshot(specs, now_utc, tz, moves)
    return Today(
        now=now_utc.astimezone(tz),
        tz=tz,
        state=state,
        logs=activity.logs_between(session, user_id, state.today - timedelta(days=1), state.today),
        weekly=activity.weekly_counts(session, user_id, state.today),
        saved=day_view(specs, state.today, tz),
        left_out=plan_store.left_out(session, user_id, state.today),
    )


def build_context(today: Today) -> dict:
    """The structure from the specification, section 6."""

    def item(o: Occurrence) -> dict:
        return {
            "name": o.activity.name,
            "start": today.clock(o.starts_at),
            "end": today.clock(o.ends_at),
            "category": o.activity.category,
            "priority": o.activity.priority,
            "status": today.status_of(o),
        }

    day = today.state.day
    now = today.state.now
    next_one = today.state.next
    return {
        "current_date": today.state.today.isoformat(),
        "current_time": today.now.strftime("%H:%M"),
        "timezone": today.tz.key,
        "current_activity": item(today.state.current[0]) if today.state.current else None,
        "next_activity": item(next_one) if next_one else None,
        "original_schedule": [item(o) for o in today.saved],
        "adjusted_schedule": [item(o) for o in day],
        "completed_activities": [
            log.name
            for log in today.logs
            if log.schedule_date == today.state.today and log.status in ("completed", "partial")
        ],
        "pending_activities": [
            item(o) for o in day if o.ends_at > now and today.status_of(o) not in FINISHED
        ],
        # Ended with nothing reported. That is "unknown", not "missed".
        "overdue_activities": [
            item(o)
            for o in day
            if o.ends_at <= now
            and today.status_of(o) is None
            and o.schedule_date == today.state.today
        ],
        "remaining_time_minutes": today.state.remaining_minutes,
        "trajectory": {},  # Phase 4
        "historical_summary": today.weekly,
    }


def schedule_lines(today: Today) -> str:
    lines = []
    for o in today.state.day:
        status = today.status_of(o)
        suffix = f" [{activity.STATUS_LABELS[status]}]" if status else ""
        times = f"{today.clock(o.starts_at)}-{today.clock(o.ends_at)}"
        lines.append(f"- {times} {o.activity.name}{suffix}")
    return "\n".join(lines) or "(no schedule saved)"


def facts(today: Today) -> str:
    context = build_context(today)

    def names(items: list[dict], limit: int = 8) -> str:
        shown = [f"{i['name']} ({i['start']}-{i['end']})" for i in items[:limit]]
        return "; ".join(shown) or "none"

    current = context["current_activity"]
    upcoming = context["next_activity"]
    skipped = [
        log.name
        for log in today.logs
        if log.schedule_date == today.state.today and log.status == "skipped"
    ]
    ahead = [i for i in context["pending_activities"] if i != current]
    suggested = today.suggestion()
    lines = [
        f"Now: {today.now:%A %d %B}, {context['current_time']}.",
        f"Scheduled right now: {names([current]) if current else 'nothing'}.",
        f"Next: {names([upcoming]) if upcoming else 'nothing'}.",
        f"Done today: {', '.join(context['completed_activities']) or 'nothing reported'}.",
        f"Skipped today: {', '.join(skipped) or 'none'}.",
        f"Ended with no update (unknown, not necessarily missed): "
        f"{names(context['overdue_activities'])}.",
        f"Still ahead today: {names(ahead)}.",
        f"High priority still ahead: {names([i for i in ahead if i['priority'] == 'high'])}.",
    ]
    if suggested:
        lines.append(
            f"Best thing to do now: {suggested.activity.name} "
            f"({today.clock(suggested.starts_at)}-{today.clock(suggested.ends_at)})."
        )
    repeats = [f"{name} {n} times" for name, n in today.weekly["skipped"].items() if n > 1]
    if repeats:
        lines.append(f"Skipped repeatedly in the last 7 days: {', '.join(repeats)}.")
    if today.left_out:
        lines.append(f"Taken off today's plan to make room: {', '.join(today.left_out)}.")
    return "\n".join(lines)
