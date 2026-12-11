from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from app import __version__
from app.api.deps import (
    USER_ID,
    ClockDep,
    ConfigDep,
    NotifierDep,
    SessionDep,
    SettingsDep,
    TimezoneDep,
)
from app.services.notify import NotificationError
from app.services.settings import Settings, SettingsUpdate, update_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str


class TimeResponse(BaseModel):
    utc: datetime
    local: datetime
    date: date
    timezone: str
    utc_offset_minutes: int


@router.get("/health")
def health(session: SessionDep) -> HealthResponse:
    session.execute(text("SELECT 1"))
    return HealthResponse(status="ok", version=__version__, database="ok")


@router.get("/time")
def current_time(clock: ClockDep, tz: TimezoneDep) -> TimeResponse:
    now = clock.now_utc()
    local = now.astimezone(tz)
    return TimeResponse(
        utc=now,
        local=local,
        date=local.date(),
        timezone=tz.key,
        utc_offset_minutes=int(local.utcoffset().total_seconds() // 60),
    )


@router.get("/settings")
def read_settings(settings: SettingsDep) -> Settings:
    return settings


@router.put("/settings")
def write_settings(update: SettingsUpdate, session: SessionDep, config: ConfigDep) -> Settings:
    return update_settings(session, USER_ID, config, update)


@router.post("/notifications/test", status_code=204)
def test_notification(notifier: NotifierDep) -> None:
    if notifier is None:
        raise HTTPException(503, "Pop-ups are not available. They need DayFlow running on Windows.")
    try:
        notifier.show("DayFlow reminder", "This is what a reminder looks like.")
    except NotificationError as error:
        raise HTTPException(502, str(error)) from error
