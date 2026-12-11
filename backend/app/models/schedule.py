from datetime import time
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, Text, Time, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin


class UploadedDocument(IdMixin, TimestampMixin, Base):
    __tablename__ = "uploaded_documents"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(64))
    file_type: Mapped[str] = mapped_column(String(8))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="previewed")
    preview: Mapped[Any] = mapped_column(JSON, default=None, nullable=True)


class ScheduleTemplate(IdMixin, TimestampMixin, Base):
    """One saved version of the user's recurring schedule (the "original")."""

    __tablename__ = "schedule_templates"
    __table_args__ = (
        Index(
            "uq_schedule_templates_one_active",
            "user_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    source: Mapped[str] = mapped_column(String(8))
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("uploaded_documents.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    activities: Mapped[list["ScheduleActivity"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="ScheduleActivity.position",
    )


class ScheduleActivity(IdMixin, TimestampMixin, Base):
    __tablename__ = "schedule_activities"
    __table_args__ = (Index("ix_schedule_activities_template_start", "template_id", "start_time"),)

    template_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_templates.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(24))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    priority: Mapped[str] = mapped_column(String(8))
    flexibility: Mapped[str] = mapped_column(String(8))
    recurrence: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(default=0)

    template: Mapped[ScheduleTemplate] = relationship(back_populates="activities")
