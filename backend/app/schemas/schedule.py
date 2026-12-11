from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.services.schedule.domain import MAX_ACTIVITIES, ActivityDraft, Issue

ScheduleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class DraftList(BaseModel):
    activities: list[ActivityDraft] = Field(max_length=MAX_ACTIVITIES)


class SaveScheduleRequest(DraftList):
    name: ScheduleName


class ValidateResponse(BaseModel):
    issues: list[Issue]


class PreviewResponse(BaseModel):
    document_id: int
    filename: str
    file_type: str
    activities: list[ActivityDraft]
    parse_notes: list[Issue]  # what the parser guessed or could not read
    issues: list[Issue]  # validation of the activities as parsed


class TemplateSummary(BaseModel):
    id: int
    name: str
    source: str
    is_active: bool
    created_at: datetime
    activity_count: int


class TemplateDetail(TemplateSummary):
    activities: list[ActivityDraft]


class ScheduleItem(BaseModel):
    """One activity on one concrete date, in the user's timezone."""

    activity_id: int
    name: str
    category: str
    priority: str
    flexibility: str
    description: str
    notes: str
    schedule_date: date
    starts_at: datetime
    ends_at: datetime
    start_label: str
    end_label: str
    duration_minutes: int
    status: str
    crosses_midnight: bool
    from_previous_day: bool
    log_status: str | None = None  # what was reported; None means nothing yet
    log_event_id: int | None = None  # the update that can be undone
    moved_from: str | None = None  # the saved start time, if today was rearranged


class LoggedItem(BaseModel):
    """Something recorded that is not a block on that day's schedule."""

    name: str
    category: str
    status: str
    time_label: str | None
    duration_minutes: int | None
    event_id: int | None


class DayResponse(BaseModel):
    date: date
    timezone: str
    schedule_name: str | None
    items: list[ScheduleItem]
    also_logged: list[LoggedItem]


class DashboardResponse(BaseModel):
    now: datetime
    date: date
    timezone: str
    greeting: str
    display_name: str
    schedule_name: str | None
    current: list[ScheduleItem]
    next: ScheduleItem | None
    today: list[ScheduleItem]
    also_logged: list[LoggedItem]
    left_out: list[str]  # taken off today's plan to make room
    planned_minutes: int
    elapsed_minutes: int
    remaining_minutes: int
