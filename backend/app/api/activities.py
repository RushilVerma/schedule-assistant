"""Logging with buttons. Uses the same service as chat and needs no AI."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import USER_ID, ClockDep, SessionDep, TimezoneDep
from app.services.activity import service as activity
from app.services.schedule import plan as plan_store
from app.services.schedule import repository
from app.services.schedule.time_engine import occurrences_on

router = APIRouter(prefix="/activities")


class ManualLog(BaseModel):
    activity_id: int
    date: date
    status: Literal["in_progress", "completed", "partial", "skipped", "postponed"]


class ActionResponse(BaseModel):
    event_id: int  # for a plan change, the change's id
    summary: str
    undone: bool
    kind: Literal["record", "plan"] = "record"


@router.post("", status_code=201)
def log_activity(
    body: ManualLog, session: SessionDep, clock: ClockDep, tz: TimezoneDep
) -> ActionResponse:
    template = repository.get_active_template(session, USER_ID)
    row = next((a for a in template.activities if a.id == body.activity_id), None) if template else None
    if row is None:
        raise HTTPException(404, "That activity is not in the current schedule.")
    spec = repository.to_spec(row)
    moves = plan_store.load_moves(session, USER_ID, body.date, body.date)
    # A block taken off today's plan can still be reported against its saved time.
    found = occurrences_on([spec], body.date, tz, moves) or occurrences_on([spec], body.date, tz)
    if not found:
        raise HTTPException(422, "That activity is not scheduled on that date.")
    now = clock.now_utc()
    today = now.astimezone(tz).date()
    if body.date > today:
        raise HTTPException(422, "That day has not happened yet.")

    occurrence = found[0]
    summary = f"{row.name}: {activity.STATUS_LABELS[body.status]}"
    change = activity.Change(
        status=body.status,
        name=row.name,
        category=row.category,
        schedule_date=body.date,
        schedule_activity_id=row.id,
        planned_start=occurrence.starts_at,
        planned_end=occurrence.ends_at,
        # Pressing "start" says when it started. Pressing "done" does not say when it ended.
        actual_start=now if body.status == "in_progress" and body.date == today else None,
    )
    event = activity.record(session, USER_ID, change, summary, "manual")
    session.commit()
    return ActionResponse(event_id=event.id, summary=summary, undone=False)


@router.post("/events/{event_id}/undo")
def undo_update(event_id: int, session: SessionDep) -> ActionResponse:
    try:
        event = activity.undo(session, USER_ID, event_id)
    except activity.UndoError as exc:
        raise HTTPException(404 if exc.missing else 409, str(exc)) from None
    session.commit()
    return ActionResponse(event_id=event.id, summary=event.payload["summary"], undone=True)
