"""What actually happened. The only code that writes activity records.

One log per scheduled activity per day; every change adds an event that can be
undone. Undo restores the earlier state and keeps the history.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ActivityEvent, ActivityLog
from app.services.audit import record_audit

STATUS_LABELS = {
    "in_progress": "started",
    "completed": "done",
    "partial": "partly done",
    "skipped": "skipped",
    "postponed": "postponed",
}
UNDONE = "undone"
_DETAILS = ("actual_start", "actual_end", "duration_minutes", "completion_percentage")


@dataclass
class Change:
    """A requested update. None means "not stated", and stays unknown."""

    status: str
    name: str
    category: str
    schedule_date: date
    schedule_activity_id: int | None = None  # None for something not on the schedule
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    actual_start: datetime | None = None
    actual_end: datetime | None = None
    duration_minutes: int | None = None
    completion_percentage: int | None = None
    notes: str = ""


class UndoError(Exception):
    def __init__(self, message: str, missing: bool = False) -> None:
        super().__init__(message)
        self.missing = missing


def logs_between(session: Session, user_id: int, first: date, last: date) -> list[ActivityLog]:
    return list(
        session.scalars(
            select(ActivityLog)
            .where(
                ActivityLog.user_id == user_id,
                ActivityLog.schedule_date.between(first, last),
                ActivityLog.status != UNDONE,
            )
            .order_by(ActivityLog.id)
        )
    )


def find_log(
    logs: list[ActivityLog], schedule_date: date, activity_id: int, name: str
) -> ActivityLog | None:
    """Match by id, falling back to name so records survive saving a new schedule version."""
    same_day = [log for log in logs if log.schedule_date == schedule_date]
    return next(
        (log for log in same_day if log.schedule_activity_id == activity_id), None
    ) or next((log for log in same_day if log.planned_start and log.name == name), None)


def _state(log: ActivityLog) -> dict:
    values = {key: getattr(log, key) for key in _DETAILS}
    for key in ("actual_start", "actual_end"):
        values[key] = values[key].isoformat() if values[key] else None
    return {"status": log.status, "notes": log.notes, **values}


def record(
    session: Session,
    user_id: int,
    change: Change,
    summary: str,
    source: str,
    message_id: int | None = None,
) -> ActivityEvent:
    """Apply a change and return the event. The caller commits."""
    log = None
    if change.schedule_activity_id is not None:
        # Includes undone logs, which are reused rather than duplicated.
        candidates = list(
            session.scalars(
                select(ActivityLog).where(
                    ActivityLog.user_id == user_id,
                    ActivityLog.schedule_date == change.schedule_date,
                )
            )
        )
        log = find_log(candidates, change.schedule_date, change.schedule_activity_id, change.name)

    before = None
    if log is None:
        log = ActivityLog(user_id=user_id, schedule_date=change.schedule_date, notes="")
        session.add(log)
    elif log.status != UNDONE:
        before = _state(log)
    else:
        log.notes = ""
        for key in _DETAILS:
            setattr(log, key, None)

    log.schedule_activity_id = change.schedule_activity_id
    log.name = change.name[:200]
    log.category = change.category
    log.planned_start = change.planned_start
    log.planned_end = change.planned_end
    log.status = change.status
    for key in _DETAILS:
        if getattr(change, key) is not None:
            setattr(log, key, getattr(change, key))
    if change.notes:
        log.notes = change.notes[:2000]
    session.flush()

    event = ActivityEvent(
        activity_log_id=log.id,
        event_type=change.status,
        occurred_at=change.actual_end or change.actual_start,
        source=source,
        payload={"before": before, "message_id": message_id, "summary": summary, "undone": False},
    )
    session.add(event)
    session.flush()
    record_audit(
        session,
        user_id,
        "activity.logged",
        "activity_log",
        log.id,
        {"summary": summary, "source": source},
        actor="ai" if source == "chat" else "user",
    )
    return event


def latest_event_ids(session: Session, log_ids: list[int]) -> dict[int, int]:
    """For each log, the newest event that can still be undone."""
    events = session.scalars(
        select(ActivityEvent)
        .where(ActivityEvent.activity_log_id.in_(log_ids), ActivityEvent.event_type != "undo")
        .order_by(ActivityEvent.id)
    )
    return {e.activity_log_id: e.id for e in events if not e.payload.get("undone")}


def undo(session: Session, user_id: int, event_id: int) -> ActivityEvent:
    """Reverse one update at the user's request. The caller commits."""
    event = session.get(ActivityEvent, event_id)
    log = session.get(ActivityLog, event.activity_log_id) if event else None
    if event is None or log is None or log.user_id != user_id or event.event_type == "undo":
        raise UndoError("That update was not found.", missing=True)
    if event.payload.get("undone"):
        raise UndoError("That update was already undone.")
    if latest_event_ids(session, [log.id]).get(log.id) != event.id:
        raise UndoError("Undo the newer update to this activity first.")

    before = event.payload.get("before")
    if before is None:
        log.status = UNDONE
    else:
        for key, value in before.items():
            if key in ("actual_start", "actual_end") and value:
                value = datetime.fromisoformat(value)
            setattr(log, key, value)
    event.payload = {**event.payload, "undone": True}
    session.add(
        ActivityEvent(
            activity_log_id=log.id,
            event_type="undo",
            source="manual",
            payload={"undoes": event.id},
        )
    )
    record_audit(session, user_id, "activity.undone", "activity_log", log.id)
    return event


def weekly_counts(session: Session, user_id: int, today: date) -> dict[str, dict[str, int]]:
    """How often each activity was done or skipped in the last seven days."""
    logs = logs_between(session, user_id, today - timedelta(days=6), today)
    return {
        status: dict(Counter(log.name for log in logs if log.status == status))
        for status in ("completed", "skipped", "postponed")
    }
