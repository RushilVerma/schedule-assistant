import logging
import mimetypes
import threading
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse

from app import __version__
from app.api import activities, ai, chat, dashboard, export, plan, schedule, system
from app.api.deps import USER_ID
from app.core.clock import Clock, SystemClock
from app.core.config import AppConfig
from app.core.security import install_security
from app.database.migrate import upgrade_database
from app.database.session import make_engine, make_session_factory
from app.models import User
from app.services.ai.gpu import GpuInfo, detect_gpus
from app.services.ai.ollama import OllamaProvider
from app.services.ai.provider import ModelProvider
from app.services.ai.status import ai_status
from app.services import reminders
from app.services.notify import Notifier
from app.services.settings import load_settings

log = logging.getLogger("uvicorn.error")

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'"
)


def create_app(
    config: AppConfig | None = None,
    clock: Clock | None = None,
    provider_factory: Callable[[str], ModelProvider] = OllamaProvider,
    gpu_probe: Callable[[], list[GpuInfo]] = detect_gpus,
    notifier: Notifier | None = None,  # None shows no pop-ups, as in tests
) -> FastAPI:
    config = config or AppConfig()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        upgrade_database(config.database_path)
        engine = make_engine(config.database_path)
        app.state.session_factory = make_session_factory(engine)
        with app.state.session_factory() as session:
            if session.get(User, USER_ID) is None:
                session.add(User(id=USER_ID))
                session.commit()
        # In the background so a slow GPU query never delays startup.
        threading.Thread(target=_log_ai_status, args=(app,), daemon=True).start()
        stop = threading.Event()
        reminding = None
        if notifier is not None:
            reminding = threading.Thread(
                target=reminders.run,
                args=(app.state.session_factory, USER_ID, config, app.state.clock, notifier, stop),
                daemon=True,
            )
            reminding.start()
        yield
        stop.set()
        if reminding:
            reminding.join(timeout=5)
        engine.dispose()

    # The interactive docs pages load scripts from a CDN, so only the schema is served.
    app = FastAPI(
        title="DayFlow AI",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.config = config
    app.state.clock = clock or SystemClock()
    app.state.provider_factory = provider_factory
    app.state.gpu_probe = gpu_probe
    app.state.notifier = notifier
    install_security(app, config)

    api = APIRouter(prefix="/api/v1")
    for module in (system, dashboard, schedule, activities, ai, chat, export, plan):
        api.include_router(module.router)
    app.include_router(api)
    _serve_frontend(app, config)
    return app


def _log_ai_status(app: FastAPI) -> None:
    try:
        with app.state.session_factory() as session:
            settings = load_settings(session, USER_ID, app.state.config)
        gpus = app.state.gpu_probe()
        status = ai_status(
            app.state.provider_factory(settings.ollama_url),
            settings.model,
            gpus,
            settings.cpu_only,
        )
    except Exception:  # a status report must never take the app down
        log.exception("Could not check AI status")
        return
    for gpu in gpus:
        log.info(
            "GPU: %s, %d MB free of %d MB", gpu.name, gpu.memory_free_mb, gpu.memory_total_mb
        )
    if status.reachable:
        log.info("Ollama %s reachable, %d model(s)", status.version, len(status.models))
    for warning in status.warnings:
        log.warning(warning)


def _serve_frontend(app: FastAPI, config: AppConfig) -> None:
    dist = config.frontend_dist.resolve()
    if not (dist / "index.html").is_file():
        return
    # The Windows registry sometimes maps .js to text/plain, which browsers refuse to run.
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("text/css", ".css")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found")
        target = (dist / path).resolve()
        if path and target.is_relative_to(dist) and target.is_file():
            return FileResponse(target)
        return FileResponse(
            dist / "index.html", headers={"Content-Security-Policy": CONTENT_SECURITY_POLICY}
        )
