"""Pop-up reminders for scheduled activities.

They run inside DayFlow itself, so they work with the browser closed.
"""

import logging
import math
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import Clock
from app.core.config import AppConfig
from app.models import ActivityLog
from app.services.activity import service as activity
from app.services.notify import NotificationError, Notifier
from app.services.schedule import plan as plan_store
from app.services.schedule import repository
from app.services.schedule.time_engine import Occurrence, occurrences_on
from app.services.settings import load_settings

# How long after the start a reminder is still worth showing, e.g. when the PC just woke up.
GRACE = timedelta(minutes=5)
CHECK_EVERY_SECONDS = 20

log = logging.getLogger("uvicorn.error")

Key = tuple[str, datetime]  # activity name and start, which survive saving a new schedule


@dataclass(frozen=True)
class Reminder:
    title: str
    body: str
    keys: tuple[Key, ...]


def due_reminders(
    occurrences: list[Occurrence],
    logs: list[ActivityLog],
    now: datetime,
    tz: ZoneInfo,
    minutes_before: int,
    shown: set[Key],
) -> list[Reminder]:
    """What should pop up now. Activities starting together share one reminder."""
    lead = timedelta(minutes=minutes_before)
    starting: dict[datetime, list[Occurrence]] = {}
    for o in occurrences:
        if not o.starts_at - lead <= now < o.starts_at + GRACE:
            continue
        if (o.activity.name, o.starts_at) in shown:
            continue
        # Nothing to remind about once the user has said what happened.
        if activity.find_log(logs, o.schedule_date, o.activity.activity_id, o.activity.name):
            continue
        starting.setdefault(o.starts_at, []).append(o)
    return [_describe(group, now, tz) for _, group in sorted(starting.items())]


def _describe(group: list[Occurrence], now: datetime, tz: ZoneInfo) -> Reminder:
    start = group[0].starts_at
    end = max(o.ends_at for o in group)
    names = " + ".join(o.activity.name for o in group)
    minutes = math.ceil((start - now).total_seconds() / 60)
    return Reminder(
        title=f"{names} in {minutes} min" if minutes > 0 else f"Time for {names}",
        body=f"{start.astimezone(tz):%H:%M} to {end.astimezone(tz):%H:%M}",
        keys=tuple((o.activity.name, o.starts_at) for o in group),
    )


def check(
    session: Session,
    user_id: int,
    config: AppConfig,
    now: datetime,
    notifier: Notifier,
    shown: set[Key],
) -> None:
    settings = load_settings(session, user_id, config)
    if not settings.reminders_enabled:
        return
    tz = ZoneInfo(settings.timezone)
    today = now.astimezone(tz).date()
    # Yesterday and tomorrow matter for activities that start close to midnight.
    days = [today + timedelta(days=offset) for offset in (-1, 0, 1)]
    specs = repository.active_specs(session, user_id)
    moves = plan_store.load_moves(session, user_id, days[0], days[-1])
    occurrences = [o for day in days for o in occurrences_on(specs, day, tz, moves)]
    logs = activity.logs_between(session, user_id, days[0], days[-1])
    minutes_before = settings.reminder_minutes_before
    for reminder in due_reminders(occurrences, logs, now, tz, minutes_before, shown):
        shown.update(reminder.keys)  # first, so a failing pop-up is not retried every pass
        try:
            notifier.show(reminder.title, reminder.body)
        except NotificationError as error:
            log.warning("Reminder not shown: %s", error)


def run(
    session_factory: sessionmaker[Session],
    user_id: int,
    config: AppConfig,
    clock: Clock,
    notifier: Notifier,
    stop: threading.Event,
) -> None:
    """Check until `stop` is set."""
    shown: set[Key] = set()
    while not stop.is_set():
        try:
            with session_factory() as session:
                check(session, user_id, config, clock.now_utc(), notifier, shown)
        except Exception:  # one bad pass must not end reminders for the rest of the day
            log.exception("Reminder check failed")
        stop.wait(CHECK_EVERY_SECONDS)
