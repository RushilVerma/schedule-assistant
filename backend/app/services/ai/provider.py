"""What the application needs from a model runtime. Ollama is one implementation."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


class ProviderError(Exception):
    """The runtime answered with a failure."""


class ProviderUnavailable(ProviderError):
    """The runtime cannot be reached."""


@dataclass(frozen=True)
class InstalledModel:
    name: str
    size_bytes: int
    parameter_size: str = ""
    quantization: str = ""


@dataclass(frozen=True)
class LoadedModel:
    name: str
    size_bytes: int
    vram_bytes: int

    @property
    def processor(self) -> str:
        if self.size_bytes <= 0:
            return "unknown"
        gpu = round(100 * min(self.vram_bytes, self.size_bytes) / self.size_bytes)
        if gpu >= 100:
            return "100% GPU"
        if gpu <= 0:
            return "100% CPU"
        return f"{gpu}% GPU / {100 - gpu}% CPU"


@dataclass(frozen=True)
class GenerationOptions:
    num_ctx: int
    temperature: float
    cpu_only: bool = False
    max_tokens: int | None = None


@dataclass(frozen=True)
class ChatChunk:
    text: str = ""
    done: bool = False
    output_tokens: int | None = None
    output_seconds: float | None = None


class ModelProvider(Protocol):
    def version(self) -> str: ...

    def installed_models(self) -> list[InstalledModel]: ...

    def loaded_models(self) -> list[LoadedModel]: ...

    def chat_stream(
        self, model: str, messages: list[dict[str, str]], options: GenerationOptions
    ) -> Iterator[ChatChunk]: ...

    def complete_json(
        self,
        model: str,
        messages: list[dict[str, str]],
        schema: dict,
        options: GenerationOptions,
    ) -> str:
        """One whole reply, constrained to the JSON schema. The caller still validates it."""
        ...


def same_model(a: str, b: str) -> bool:
    """"llama3" and "llama3:latest" name the same model."""

    def full(name: str) -> str:
        return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"

    return full(a) == full(b)
