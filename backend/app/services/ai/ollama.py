import json
from collections.abc import Iterator

import httpx

from app.services.ai.provider import (
    ChatChunk,
    GenerationOptions,
    InstalledModel,
    LoadedModel,
    ProviderError,
    ProviderUnavailable,
)

STATUS_TIMEOUT = httpx.Timeout(3.0)
# Loading a model from disk can take a while before the first token.
CHAT_TIMEOUT = httpx.Timeout(10.0, read=300.0)


class OllamaProvider:
    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self.base_url = base_url
        self._transport = transport

    def _client(self, timeout: httpx.Timeout) -> httpx.Client:
        # trust_env=False: never route local traffic through a configured proxy.
        return httpx.Client(
            base_url=self.base_url, timeout=timeout, trust_env=False, transport=self._transport
        )

    def _unavailable(self) -> ProviderUnavailable:
        return ProviderUnavailable(f"Cannot reach Ollama at {self.base_url}.")

    def _get(self, path: str) -> dict:
        try:
            with self._client(STATUS_TIMEOUT) as client:
                response = client.get(path)
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise self._unavailable() from exc

    def version(self) -> str:
        return str(self._get("/api/version").get("version", "unknown"))

    def installed_models(self) -> list[InstalledModel]:
        return [
            InstalledModel(
                name=m["name"],
                size_bytes=m.get("size", 0),
                parameter_size=(m.get("details") or {}).get("parameter_size", ""),
                quantization=(m.get("details") or {}).get("quantization_level", ""),
            )
            for m in self._get("/api/tags").get("models", [])
        ]

    def loaded_models(self) -> list[LoadedModel]:
        return [
            LoadedModel(
                name=m["name"],
                size_bytes=m.get("size", 0),
                vram_bytes=m.get("size_vram", 0),
            )
            for m in self._get("/api/ps").get("models", [])
        ]

    @staticmethod
    def _payload(
        model: str, messages: list[dict[str, str]], options: GenerationOptions, stream: bool
    ) -> dict:
        model_options: dict = {"num_ctx": options.num_ctx, "temperature": options.temperature}
        if options.cpu_only:
            model_options["num_gpu"] = 0
        if options.max_tokens:
            model_options["num_predict"] = options.max_tokens
        return {
            "model": model,
            "messages": messages,
            "stream": stream,
            "think": False,
            "options": model_options,
        }

    def complete_json(
        self,
        model: str,
        messages: list[dict[str, str]],
        schema: dict,
        options: GenerationOptions,
    ) -> str:
        payload = {**self._payload(model, messages, options, stream=False), "format": schema}
        try:
            with self._client(CHAT_TIMEOUT) as client:
                response = client.post("/api/chat", json=payload)
                if response.status_code != 200:
                    raise ProviderError(_error_text(response))
                return (response.json().get("message") or {}).get("content", "")
        except httpx.HTTPError as exc:
            raise self._unavailable() from exc
        except ValueError as exc:
            raise ProviderError("Ollama sent a reply that could not be read.") from exc

    def chat_stream(
        self, model: str, messages: list[dict[str, str]], options: GenerationOptions
    ) -> Iterator[ChatChunk]:
        payload = self._payload(model, messages, options, stream=True)
        try:
            with (
                self._client(CHAT_TIMEOUT) as client,
                client.stream("POST", "/api/chat", json=payload) as response,
            ):
                if response.status_code != 200:
                    response.read()
                    raise ProviderError(_error_text(response))
                for line in response.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        raise ProviderError(str(data["error"]))
                    text = (data.get("message") or {}).get("content", "")
                    if data.get("done"):
                        nanoseconds = data.get("eval_duration")
                        yield ChatChunk(
                            text=text,
                            done=True,
                            output_tokens=data.get("eval_count"),
                            output_seconds=nanoseconds / 1e9 if nanoseconds else None,
                        )
                        return
                    if text:
                        yield ChatChunk(text=text)
        except httpx.HTTPError as exc:
            raise self._unavailable() from exc
        except ValueError as exc:
            raise ProviderError("Ollama sent a reply that could not be read.") from exc


def _error_text(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"])
    except (ValueError, KeyError, TypeError):
        return f"Ollama returned HTTP {response.status_code}."
