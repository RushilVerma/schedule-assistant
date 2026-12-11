"""Converts domain objects into response shapes."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import ActivityLog, ScheduleTemplate
from app.schemas.schedule import LoggedItem, ScheduleItem, TemplateDetail, TemplateSummary
from app.services.activity import service as activity
from app.services.schedule.domain import ActivityDraft, format_hhmm
from app.services.schedule.time_engine import Occurrence


def schedule_item(o: Occurrence, now: datetime, today: date, tz: ZoneInfo) -> ScheduleItem:
    starts, ends = o.starts_at.astimezone(tz), o.ends_at.astimezone(tz)
    a = o.activity
    return ScheduleItem(
        activity_id=a.activity_id,
        name=a.name,
        category=a.category,
        priority=a.priority,
        flexibility=a.flexibility,
        description=a.description,
        notes=a.notes,
        schedule_date=o.schedule_date,
        starts_at=starts,
        ends_at=ends,
        start_label=format_hhmm(starts.time()),
        end_label=format_hhmm(ends.time()),
        duration_minutes=o.duration_minutes,
        status=o.status(now),
        crosses_midnight=o.crosses_midnight,
        from_previous_day=o.schedule_date < today,
        moved_from=format_hhmm(o.moved_from.astimezone(tz).time())
        if o.moved_from and o.moved_from != o.starts_at
        else None,
    )


class DayLog:
    """What was reported on one date (and the night before, for blocks crossing midnight)."""

    def __init__(self, session: Session, user_id: int, day: date) -> None:
        self.day = day
        self.logs = activity.logs_between(session, user_id, day - timedelta(days=1), day)
        self.event_ids = activity.latest_event_ids(session, [log.id for log in self.logs])

    def _log_for(self, o: Occurrence) -> ActivityLog | None:
        return activity.find_log(self.logs, o.schedule_date, o.activity.activity_id, o.activity.name)

    def item(self, o: Occurrence, now: datetime, tz: ZoneInfo) -> ScheduleItem:
        item = schedule_item(o, now, self.day, tz)
        if log := self._log_for(o):
            item.log_status = log.status
            item.log_event_id = self.event_ids.get(log.id)
        return item

    def unscheduled(self, shown: list[Occurrence], tz: ZoneInfo) -> list[LoggedItem]:
        matched = {log.id for o in shown if (log := self._log_for(o))}
        items = []
        for log in self.logs:
            if log.schedule_date != self.day or log.id in matched:
                continue
            when = log.actual_start or log.actual_end
            items.append(
                LoggedItem(
                    name=log.name,
                    category=log.category,
                    status=log.status,
                    time_label=format_hhmm(when.astimezone(tz).time()) if when else None,
                    duration_minutes=log.duration_minutes,
                    event_id=self.event_ids.get(log.id),
                )
            )
        return items


def template_summary(template: ScheduleTemplate) -> TemplateSummary:
    return TemplateSummary(
        id=template.id,
        name=template.name,
        source=template.source,
        is_active=template.is_active,
        created_at=template.created_at,
        activity_count=len(template.activities),
    )


def template_detail(template: ScheduleTemplate) -> TemplateDetail:
    return TemplateDetail(
        **template_summary(template).model_dump(),
        activities=[
            ActivityDraft(
                name=a.name,
                category=a.category,
                start_time=format_hhmm(a.start_time),
                end_time=format_hhmm(a.end_time),
                priority=a.priority,
                flexibility=a.flexibility,
                recurrence=a.recurrence,
                description=a.description,
                notes=a.notes,
            )
            for a in template.activities
        ],
    )
