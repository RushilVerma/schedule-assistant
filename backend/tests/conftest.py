from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from app.core.config import AppConfig
from app.main import create_app
from app.services.ai.gpu import GpuInfo
from app.services.ai.provider import ChatChunk, InstalledModel, LoadedModel

IST = ZoneInfo("Asia/Kolkata")


class FakeProvider:
    def __init__(self, _url: str = "") -> None:
        pass

    def version(self):
        return "test"

    def installed_models(self):
        return [InstalledModel("qwen3.5:4b", 3_300_000_000, "4.2B", "Q4_K_M")]

    def loaded_models(self):
        return [LoadedModel("qwen3.5:4b", 4_000_000_000, 3_000_000_000)]

    def complete_json(self, model, messages, schema, options):
        return '{"updates": [], "clarification": null}'

    def chat_stream(self, model, messages, options):
        yield ChatChunk("Ready ")
        yield ChatChunk("to plan.")
        yield ChatChunk(done=True, output_tokens=4, output_seconds=0.5)


def make_config(tmp_path, **overrides) -> AppConfig:
    values = {"data_dir": tmp_path / "data", "frontend_dist": tmp_path / "no-frontend"}
    return AppConfig(_env_file=None, **{**values, **overrides})


@pytest.fixture
def clock():
    # Friday 11 December 2026, 10:00 in India.
    return FixedClock(datetime(2026, 12, 11, 10, 0, tzinfo=IST))


@pytest.fixture
def config(tmp_path):
    return make_config(tmp_path)


@pytest.fixture
def client(config, clock):
    app = create_app(
        config,
        clock=clock,
        provider_factory=FakeProvider,
        gpu_probe=lambda: [GpuInfo("Test GPU", 4096, 1000, 3096)],
    )
    with TestClient(app) as test_client:
        test_client.put("/api/v1/settings", json={"timezone": "Asia/Kolkata"})
        yield test_client
