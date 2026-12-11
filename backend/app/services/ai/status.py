"""One report on whether inference can run, and how well."""

from pydantic import BaseModel

from app.services.ai.gpu import GpuInfo
from app.services.ai.provider import ModelProvider, ProviderError, same_model

MEMORY_PRESSURE = 0.9


class ModelEntry(BaseModel):
    name: str
    size_bytes: int
    parameter_size: str
    quantization: str
    processor: str | None = None  # set while the model is loaded


class GpuEntry(BaseModel):
    name: str
    memory_total_mb: int
    memory_used_mb: int
    memory_free_mb: int


class AiStatus(BaseModel):
    reachable: bool
    version: str | None = None
    selected_model: str
    selected_installed: bool = False
    models: list[ModelEntry] = []
    gpus: list[GpuEntry] = []
    warnings: list[str] = []


def ai_status(
    provider: ModelProvider, selected_model: str, gpus: list[GpuInfo], cpu_only: bool
) -> AiStatus:
    status = AiStatus(
        reachable=False,
        selected_model=selected_model,
        gpus=[GpuEntry(**vars(g)) for g in gpus],
    )
    try:
        status.version = provider.version()
        installed = provider.installed_models()
        loaded = provider.loaded_models()
    except ProviderError:
        status.warnings.append(
            "Ollama is not running, so AI features are off. Your schedule still works. "
            "Start Ollama from the Start menu."
        )
        return status

    status.reachable = True
    processors = {m.name: m.processor for m in loaded}
    status.models = [
        ModelEntry(
            name=m.name,
            size_bytes=m.size_bytes,
            parameter_size=m.parameter_size,
            quantization=m.quantization,
            processor=processors.get(m.name),
        )
        for m in installed
    ]
    selected = next((m for m in installed if same_model(m.name, selected_model)), None)
    status.selected_installed = selected is not None

    if selected is None:
        status.warnings.append(
            f"'{selected_model}' is not installed. Pick an installed model, "
            f"or run: ollama pull {selected_model}"
        )
        return status
    if cpu_only:
        return status

    running = next((m for m in loaded if same_model(m.name, selected_model)), None)
    if running:
        if running.vram_bytes < running.size_bytes:
            status.warnings.append(
                f"The model is running {running.processor}, so replies will be slower."
            )
    elif gpus:
        gpu = max(gpus, key=lambda g: g.memory_free_mb)
        needed_mb = selected.size_bytes / (1024 * 1024)
        if needed_mb > gpu.memory_free_mb:
            status.warnings.append(
                f"Only {gpu.memory_free_mb / 1024:.1f} GB of GPU memory is free and the model "
                f"needs at least {needed_mb / 1024:.1f} GB, so part of it will run on the CPU. "
                "Close GPU-heavy apps, pick a smaller model, or turn on CPU mode."
            )
        elif gpu.memory_used_mb / max(gpu.memory_total_mb, 1) > MEMORY_PRESSURE:
            status.warnings.append("GPU memory is almost full.")
    return status
