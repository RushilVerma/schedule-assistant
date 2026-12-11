"""Adjusted and actual records. Written from Phase 2 onward."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime, utc_now


class DailySchedule(IdMixin, TimestampMixin, Base):
    __tablename__ = "daily_schedules"
    __table_args__ = (UniqueConstraint("user_id", "schedule_date", "variant"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("schedule_templates.id", ondelete="SET NULL")
    )
    schedule_date: Mapped[date] = mapped_column(Date)
    variant: Mapped[str] = mapped_column(String(8))
    timezone: Mapped[str] = mapped_column(String(64))


class ActivityLog(IdMixin, TimestampMixin, Base):
    __tablename__ = "activity_logs"
    __table_args__ = (Index("ix_activity_logs_user_date", "user_id", "schedule_date"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    daily_schedule_id: Mapped[int | None] = mapped_column(
        ForeignKey("daily_schedules.id", ondelete="SET NULL")
    )
    schedule_activity_id: Mapped[int | None] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="SET NULL")
    )
    schedule_date: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16))
    planned_start: Mapped[datetime | None] = mapped_column(UTCDateTime)
    planned_end: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Null means "the user did not say". Never fill these with guesses.
    actual_start: Mapped[datetime | None] = mapped_column(UTCDateTime)
    actual_end: Mapped[datetime | None] = mapped_column(UTCDateTime)
    duration_minutes: Mapped[int | None]
    completion_percentage: Mapped[int | None]
    notes: Mapped[str] = mapped_column(Text, default="")


class ActivityEvent(IdMixin, Base):
    __tablename__ = "activity_events"

    activity_log_id: Mapped[int] = mapped_column(
        ForeignKey("activity_logs.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    source: Mapped[str] = mapped_column(String(8))
    payload: Mapped[Any] = mapped_column(JSON, default=dict)


class PlanChange(IdMixin, TimestampMixin, Base):
    """One rearrangement of a day. The saved schedule is never edited."""

    __tablename__ = "plan_changes"
    __table_args__ = (Index("ix_plan_changes_user_date", "user_id", "schedule_date"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    schedule_date: Mapped[date] = mapped_column(Date)
    moves: Mapped[Any] = mapped_column(JSON)  # [{activity_id, name, start, end}]
    summary: Mapped[str] = mapped_column(Text)
    message_id: Mapped[int | None]
    undone: Mapped[bool] = mapped_column(Boolean, default=False)
