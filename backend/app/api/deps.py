from collections.abc import Iterator
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.config import AppConfig
from app.services.ai.provider import ModelProvider
from app.services.notify import Notifier
from app.services.settings import Settings, load_settings

# DayFlow is a single-user local application.
USER_ID = 1


def get_config(request: Request) -> AppConfig:
    return request.app.state.config


def get_clock(request: Request) -> Clock:
    return request.app.state.clock


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


ConfigDep = Annotated[AppConfig, Depends(get_config)]
ClockDep = Annotated[Clock, Depends(get_clock)]
SessionDep = Annotated[Session, Depends(get_session)]


def get_settings(session: SessionDep, config: ConfigDep) -> Settings:
    return load_settings(session, USER_ID, config)


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_timezone(settings: SettingsDep) -> ZoneInfo:
    return ZoneInfo(settings.timezone)


def get_provider(request: Request, settings: SettingsDep) -> ModelProvider:
    return request.app.state.provider_factory(settings.ollama_url)


def get_notifier(request: Request) -> Notifier | None:
    return request.app.state.notifier


TimezoneDep = Annotated[ZoneInfo, Depends(get_timezone)]
NotifierDep = Annotated[Notifier | None, Depends(get_notifier)]
ProviderDep = Annotated[ModelProvider, Depends(get_provider)]
