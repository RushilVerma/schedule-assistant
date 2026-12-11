"""Builds the Excel download: the schedule, what happened, and the chat.

Names and messages are untrusted text, so every one is written as plain text and
can never turn into a spreadsheet formula.
"""

import io
from datetime import date, datetime
from string import ascii_uppercase
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ActivityLog, Conversation, Message
from app.services.activity import service as activity
from app.services.schedule import plan as plan_store
from app.services.schedule import repository
from app.services.schedule.time_engine import Occurrence, day_view

MAX_CELL_CHARS = 32_000  # Excel's limit is slightly higher
EVERYTHING = (date(2000, 1, 1), date(2100, 12, 31))


def build_workbook(session: Session, user_id: int, now: datetime, tz: ZoneInfo) -> bytes:
    def clock(moment: datetime | None) -> str:
        return f"{moment.astimezone(tz):%H:%M}" if moment else ""

    template = repository.get_active_template(session, user_id)
    activities = template.activities if template else []
    logs = activity.logs_between(session, user_id, *EVERYTHING)
    today = now.astimezone(tz).date()

    workbook = Workbook()
    workbook.remove(workbook.active)

    # First, and with these headings, so the file can be imported again.
    _add_sheet(
        workbook,
        "Schedule",
        ["Activity", "Start", "End", "Category", "Priority", "Flexibility", "Days",
         "Description", "Notes"],
        [
            [a.name, f"{a.start_time:%H:%M}", f"{a.end_time:%H:%M}", a.category, a.priority,
             a.flexibility, a.recurrence, a.description, a.notes]
            for a in activities
        ],
        [28, 8, 8, 12, 10, 12, 14, 30, 30],
    )

    occurrences = day_view(
        [repository.to_spec(a) for a in activities],
        today,
        tz,
        plan_store.moves_around(session, user_id, today),
    )
    _add_sheet(
        workbook,
        "Today",
        ["Start", "End", "Activity", "Category", "Status"],
        _today_rows(occurrences, logs, today, now, clock),
        [8, 8, 28, 12, 14],
    )

    _add_sheet(
        workbook,
        "History",
        ["Date", "Activity", "Category", "Status", "Planned start", "Planned end",
         "Actual start", "Actual end", "Minutes", "Percent done", "Notes"],
        [
            [log.schedule_date.isoformat(), log.name, log.category, _label(log),
             clock(log.planned_start), clock(log.planned_end), clock(log.actual_start),
             clock(log.actual_end), log.duration_minutes, log.completion_percentage, log.notes]
            for log in sorted(logs, key=lambda log: (log.schedule_date, log.id))
        ],
        [12, 28, 12, 12, 13, 12, 12, 11, 9, 13, 30],
    )

    messages = session.scalars(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.user_id == user_id)
        .order_by(Message.id)
    )
    _add_sheet(
        workbook,
        "Chat",
        ["When", "Who", "Message"],
        [
            [f"{m.created_at.astimezone(tz):%Y-%m-%d %H:%M}",
             "You" if m.role == "user" else "DayFlow", m.content]
            for m in messages
        ],
        [17, 9, 90],
    )

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _label(log: ActivityLog) -> str:
    return activity.STATUS_LABELS.get(log.status, log.status).capitalize()


def _today_rows(
    occurrences: list[Occurrence], logs: list[ActivityLog], today: date, now: datetime, clock
) -> list[list]:
    """Today's blocks with what was reported, then anything done off the schedule."""
    rows = []
    matched = set()
    for o in occurrences:
        log = activity.find_log(logs, o.schedule_date, o.activity.activity_id, o.activity.name)
        if log:
            matched.add(log.id)
            status = _label(log)
        else:
            status = {"past": "Not recorded", "current": "Now", "upcoming": "Upcoming"}[
                o.status(now)
            ]
        rows.append(
            [clock(o.starts_at), clock(o.ends_at), o.activity.name, o.activity.category, status]
        )
    rows.extend(
        [clock(log.actual_start), clock(log.actual_end), log.name, log.category, _label(log)]
        for log in logs
        if log.schedule_date == today and log.id not in matched
    )
    return rows


def _add_sheet(
    workbook: Workbook, title: str, headings: list[str], rows: list[list], widths: list[int]
) -> None:
    sheet = workbook.create_sheet(title)
    for row_number, row in enumerate([headings, *rows], start=1):
        for column, value in enumerate(row, start=1):
            if isinstance(value, str):
                cell = sheet.cell(row_number, column)
                cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)[:MAX_CELL_CHARS]
                cell.data_type = "s"  # so text starting with "=" is not run as a formula
            else:
                sheet.cell(row_number, column, value)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"
    for letter, width in zip(ascii_uppercase, widths):
        sheet.column_dimensions[letter].width = width
