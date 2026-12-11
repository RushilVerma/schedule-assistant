import json

import httpx
import pytest

from app.services.ai.gpu import GpuInfo, parse_gpu_csv
from app.services.ai.ollama import OllamaProvider
from app.services.ai.provider import (
    GenerationOptions,
    ProviderError,
    ProviderUnavailable,
    same_model,
)
from app.services.ai.status import ai_status
from conftest import FakeProvider


def provider(handler):
    return OllamaProvider("http://127.0.0.1:11434", transport=httpx.MockTransport(handler))


def test_streaming_chat_sends_settings_and_yields_chunks():
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        lines = [
            {"message": {"content": "Hel"}, "done": False},
            {"message": {"content": "lo"}, "done": False},
            {"message": {"content": ""}, "done": True, "eval_count": 2, "eval_duration": 10**9},
        ]
        return httpx.Response(200, text="\n".join(json.dumps(line) for line in lines))

    options = GenerationOptions(num_ctx=2048, temperature=0.2, cpu_only=True, max_tokens=5)
    chunks = list(provider(handler).chat_stream("m:1b", [], options))

    assert "".join(c.text for c in chunks) == "Hello"
    assert chunks[-1].done and chunks[-1].output_seconds == 1.0
    assert sent["options"] == {"num_ctx": 2048, "temperature": 0.2, "num_gpu": 0, "num_predict": 5}
    assert sent["stream"] is True and sent["think"] is False


def test_structured_reply_asks_ollama_to_follow_the_schema():
    sent = {}
    schema = {"type": "object"}

    def handler(request):
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": '{"ok": true}'}, "done": True})

    reply = provider(handler).complete_json("m:1b", [], schema, GenerationOptions(2048, 0.0))

    assert reply == '{"ok": true}'
    assert sent["format"] == schema
    assert sent["stream"] is False and sent["think"] is False


def test_ollama_error_message_is_passed_on():
    p = provider(lambda r: httpx.Response(500, json={"error": "out of memory"}))
    with pytest.raises(ProviderError, match="out of memory"):
        list(p.chat_stream("m", [], GenerationOptions(2048, 0.2)))


def test_connection_failure_means_unavailable():
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ProviderUnavailable):
        provider(refuse).installed_models()


def test_model_names_with_and_without_latest():
    assert same_model("llama3", "llama3:latest")
    assert not same_model("qwen3.5:4b", "qwen3.5:2b")


def test_parse_nvidia_smi_output():
    output = "NVIDIA GeForce RTX 3050 Laptop GPU, 4096, 2039, 1924\n"
    assert parse_gpu_csv(output) == [
        GpuInfo("NVIDIA GeForce RTX 3050 Laptop GPU", 4096, 2039, 1924)
    ]
    assert parse_gpu_csv("N/A") == []


class Unloaded(FakeProvider):
    def loaded_models(self):
        return []


def test_warns_when_the_model_will_not_fit_in_free_gpu_memory():
    status = ai_status(Unloaded(), "qwen3.5:4b", [GpuInfo("g", 4096, 2200, 1896)], cpu_only=False)
    assert "Only 1.9 GB" in status.warnings[0]


def test_no_gpu_warning_in_cpu_mode():
    status = ai_status(Unloaded(), "qwen3.5:4b", [GpuInfo("g", 4096, 4000, 96)], cpu_only=True)
    assert status.warnings == []


def test_works_without_gpu_information():
    assert ai_status(Unloaded(), "qwen3.5:4b", [], cpu_only=False).warnings == []
