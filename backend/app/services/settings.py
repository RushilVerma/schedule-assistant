"""User-editable settings, stored in `preferences` with defaults from AppConfig."""

from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import is_valid_timezone, system_timezone_name
from app.core.config import AppConfig
from app.models import Preference, User
from app.services.audit import record_audit

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


class Settings(BaseModel):
    display_name: str
    timezone: str
    ollama_url: str
    model: str
    num_ctx: int
    temperature: float
    cpu_only: bool
    reminders_enabled: bool
    reminder_minutes_before: int


class SettingsUpdate(BaseModel):
    """Any subset of the settings."""

    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    display_name: str | None = Field(None, max_length=80)
    timezone: str | None = None
    ollama_url: str | None = None
    model: str | None = Field(None, pattern=r"^[A-Za-z0-9._:/-]{1,120}$")
    num_ctx: int | None = Field(None, ge=1024, le=32768)
    temperature: float | None = Field(None, ge=0, le=2)
    cpu_only: bool | None = None
    reminders_enabled: bool | None = None
    reminder_minutes_before: int | None = Field(None, ge=0, le=60)

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value):
        if value is not None and not is_valid_timezone(value):
            raise ValueError("Unknown timezone")
        return value

    @field_validator("ollama_url")
    @classmethod
    def local_ollama_only(cls, value):
        if value is None:
            return value
        parts = urlsplit(value.strip())
        _ = parts.port  # raises ValueError for a bad port
        if (
            parts.scheme not in ("http", "https")
            or parts.hostname not in LOOPBACK_HOSTS
            or parts.username
            or parts.path not in ("", "/")
            or parts.query
        ):
            raise ValueError("Ollama must run on this computer, e.g. http://127.0.0.1:11434")
        return f"{parts.scheme}://{parts.netloc}"


def load_settings(session: Session, user_id: int, config: AppConfig) -> Settings:
    stored = {
        p.key: p.value
        for p in session.scalars(select(Preference).where(Preference.user_id == user_id))
    }
    user = session.get(User, user_id)
    defaults = {
        "timezone": system_timezone_name(),
        "ollama_url": config.ollama_url,
        "model": config.default_model,
        "num_ctx": config.default_num_ctx,
        "temperature": config.default_temperature,
        "cpu_only": False,
        "reminders_enabled": True,
        "reminder_minutes_before": 5,
    }
    values = {key: stored.get(key, default) for key, default in defaults.items()}
    return Settings(display_name=user.display_name if user else "", **values)


def update_settings(
    session: Session, user_id: int, config: AppConfig, update: SettingsUpdate
) -> Settings:
    """Apply an update and commit."""
    changes = update.model_dump(exclude_unset=True, exclude_none=True)
    if "display_name" in changes:
        session.get(User, user_id).display_name = changes["display_name"].strip()

    for key, value in changes.items():
        if key == "display_name":
            continue
        preference = session.scalar(
            select(Preference).where(Preference.user_id == user_id, Preference.key == key)
        )
        if preference:
            preference.value = value
        else:
            session.add(Preference(user_id=user_id, key=key, value=value))

    if changes:
        record_audit(session, user_id, "settings.updated", "settings", details=changes)
    session.commit()
    return load_settings(session, user_id, config)
