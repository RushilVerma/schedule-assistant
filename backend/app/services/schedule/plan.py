"""Saves, loads and undoes rearrangements of a day. Callers own the transaction."""

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PlanChange
from app.services.activity.service import UndoError
from app.services.audit import record_audit
from app.services.schedule.time_engine import Move


def changes_between(session: Session, user_id: int, first: date, last: date) -> list[PlanChange]:
    """Rearrangements still in force, oldest first."""
    return list(
        session.scalars(
            select(PlanChange)
            .where(
                PlanChange.user_id == user_id,
                PlanChange.schedule_date.between(first, last),
                PlanChange.undone.is_(False),
            )
            .order_by(PlanChange.id)
        )
    )


def _time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def load_moves(session: Session, user_id: int, first: date, last: date) -> dict[date, list[Move]]:
    moves: dict[date, list[Move]] = {}
    for change in changes_between(session, user_id, first, last):
        moves.setdefault(change.schedule_date, []).extend(
            Move(m["activity_id"], m["name"], _time(m["start"]), _time(m["end"]))
            for m in change.moves
        )
    return moves


def moves_around(session: Session, user_id: int, today: date) -> dict[date, list[Move]]:
    """Everything a view of today and the week ahead needs."""
    return load_moves(session, user_id, today - timedelta(days=1), today + timedelta(days=7))


def left_out(session: Session, user_id: int, day: date) -> list[str]:
    """Names of blocks taken off that day's plan."""
    moves = load_moves(session, user_id, day, day).get(day, [])
    return list(dict.fromkeys(m.name for m in moves if m.starts_at is None))


def save_change(
    session: Session,
    user_id: int,
    day: date,
    moves: list[Move],
    summary: str,
    message_id: int | None,
) -> PlanChange:
    change = PlanChange(
        user_id=user_id,
        schedule_date=day,
        moves=[
            {
                "activity_id": m.activity_id,
                "name": m.name,
                "start": m.starts_at.isoformat() if m.starts_at else None,
                "end": m.ends_at.isoformat() if m.ends_at else None,
            }
            for m in moves
        ],
        summary=summary,
        message_id=message_id,
    )
    session.add(change)
    session.flush()
    record_audit(
        session, user_id, "plan.changed", "plan_change", change.id, {"summary": summary}, actor="ai"
    )
    return change


def undo_change(session: Session, user_id: int, change_id: int) -> PlanChange:
    change = session.get(PlanChange, change_id)
    if change is None or change.user_id != user_id:
        raise UndoError("That change was not found.", missing=True)
    if change.undone:
        raise UndoError("That change was already undone.")
    day = change.schedule_date
    if changes_between(session, user_id, day, day)[-1].id != change.id:
        raise UndoError("Undo the newer rearrangement first.")
    change.undone = True
    session.flush()
    record_audit(session, user_id, "plan.undone", "plan_change", change.id)
    return change
