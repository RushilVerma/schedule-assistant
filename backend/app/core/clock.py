"""The backend is the only authority on the current time."""

from datetime import datetime, timezone
from typing import Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tzlocal import get_localzone_name


class Clock(Protocol):
    def now_utc(self) -> datetime: ...


class SystemClock:
    def now_utc(self) -> datetime:
        return datetime.now(timezone.utc)


class FixedClock:
    """A clock that always returns the same instant. Used by tests."""

    def __init__(self, instant: datetime) -> None:
        if instant.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware datetime")
        self.instant = instant.astimezone(timezone.utc)

    def now_utc(self) -> datetime:
        return self.instant


def is_valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return False
    return True


def system_timezone_name() -> str:
    try:
        name = get_localzone_name()
    except Exception:  # tzlocal raises several unrelated types on odd systems
        return "UTC"
    return name if name and is_valid_timezone(name) else "UTC"
