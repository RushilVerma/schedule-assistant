"""Goals, trajectory, memory and reviews. Written from Phase 4 onward."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class Goal(IdMixin, TimestampMixin, Base):
    __tablename__ = "goals"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(24), default="other")
    status: Mapped[str] = mapped_column(String(16), default="active")
    target_date: Mapped[date | None] = mapped_column(Date)


class TrajectorySnapshot(IdMixin, TimestampMixin, Base):
    __tablename__ = "trajectory_snapshots"
    __table_args__ = (Index("ix_trajectory_snapshots_user_date", "user_id", "schedule_date"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    schedule_date: Mapped[date] = mapped_column(Date)
    taken_at: Mapped[datetime] = mapped_column(UTCDateTime)
    severity: Mapped[str] = mapped_column(String(8))
    score: Mapped[float]
    details: Mapped[Any] = mapped_column(JSON, default=dict)


class Alert(IdMixin, TimestampMixin, Base):
    __tablename__ = "alerts"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("trajectory_snapshots.id", ondelete="SET NULL")
    )
    severity: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str] = mapped_column(Text)
    affected_activities: Mapped[Any] = mapped_column(JSON, default=list)
    evidence: Mapped[Any] = mapped_column(JSON, default=list)
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    recoverable: Mapped[bool] = mapped_column(Boolean, default=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class MemoryEntry(IdMixin, TimestampMixin, Base):
    __tablename__ = "memory_entries"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16))
    # An AI suggestion is not a preference until the user confirms it.
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence: Mapped[Any] = mapped_column(JSON, default=list)


class DailyReview(IdMixin, TimestampMixin, Base):
    __tablename__ = "daily_reviews"
    __table_args__ = (UniqueConstraint("user_id", "review_date"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    review_date: Mapped[date] = mapped_column(Date)
    assessment: Mapped[str] = mapped_column(String(24))
    summary: Mapped[str] = mapped_column(Text, default="")
    stats: Mapped[Any] = mapped_column(JSON, default=dict)


class WeeklyReview(IdMixin, TimestampMixin, Base):
    __tablename__ = "weekly_reviews"
    __table_args__ = (UniqueConstraint("user_id", "week_start"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    week_start: Mapped[date] = mapped_column(Date)
    summary: Mapped[str] = mapped_column(Text, default="")
    stats: Mapped[Any] = mapped_column(JSON, default=dict)
