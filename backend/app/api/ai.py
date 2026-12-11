import json
import time
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.deps import ProviderDep, SettingsDep
from app.services.ai.provider import GenerationOptions, ProviderError, same_model
from app.services.ai.status import AiStatus, ai_status

router = APIRouter(prefix="/models")

TEST_MESSAGES = [
    {"role": "system", "content": "You are DayFlow, a calm and practical daily planning mentor."},
    {"role": "user", "content": "In one short sentence, say you are ready to help plan my day."},
]
TEST_MAX_TOKENS = 80


@router.get("")
def models(request: Request, provider: ProviderDep, settings: SettingsDep) -> AiStatus:
    gpus = request.app.state.gpu_probe()
    return ai_status(provider, settings.model, gpus, settings.cpu_only)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/test")
def test_model(provider: ProviderDep, settings: SettingsDep) -> StreamingResponse:
    """Stream a short reply and report speed. Checks the model exists first."""
    try:
        installed = provider.installed_models()
    except ProviderError as exc:
        raise HTTPException(503, str(exc)) from None
    if not any(same_model(m.name, settings.model) for m in installed):
        raise HTTPException(404, f"'{settings.model}' is not installed.")

    options = GenerationOptions(
        num_ctx=settings.num_ctx,
        temperature=settings.temperature,
        cpu_only=settings.cpu_only,
        max_tokens=TEST_MAX_TOKENS,
    )

    def events() -> Iterator[str]:
        started = time.perf_counter()
        first_token_ms = None
        try:
            for chunk in provider.chat_stream(settings.model, TEST_MESSAGES, options):
                if chunk.text:
                    if first_token_ms is None:
                        first_token_ms = round((time.perf_counter() - started) * 1000)
                    yield sse("token", {"text": chunk.text})
                if chunk.done:
                    speed = None
                    if chunk.output_tokens and chunk.output_seconds:
                        speed = round(chunk.output_tokens / chunk.output_seconds, 1)
                    processor = next(
                        (
                            m.processor
                            for m in provider.loaded_models()
                            if same_model(m.name, settings.model)
                        ),
                        None,
                    )
                    yield sse(
                        "done",
                        {
                            "model": settings.model,
                            "first_token_ms": first_token_ms,
                            "total_ms": round((time.perf_counter() - started) * 1000),
                            "tokens": chunk.output_tokens,
                            "tokens_per_second": speed,
                            "processor": processor,
                        },
                    )
        except ProviderError as exc:
            yield sse("error", {"message": str(exc)})

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )
