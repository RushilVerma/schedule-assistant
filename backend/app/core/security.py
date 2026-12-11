"""Protections for a localhost web app.

Binding to 127.0.0.1 is not enough on its own: a web page open in the user's
browser can still send requests to localhost. Two checks close that gap.
"""

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import AppConfig

LOOPBACK_NAMES = ("127.0.0.1", "localhost")
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def is_allowed_origin(origin: str, ports: set[int]) -> bool:
    try:
        parts = urlsplit(origin)
        port = parts.port
    except ValueError:
        return False
    return parts.scheme == "http" and parts.hostname in LOOPBACK_NAMES and port in ports


def install_security(app: FastAPI, config: AppConfig) -> None:
    ports = {config.port, config.dev_port}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Browsers send Origin on cross-site writes; local scripts send none.
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin and not is_allowed_origin(origin, ports):
            return JSONResponse({"detail": "Cross-origin request refused."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    # Rejects DNS-rebinding: the Host header must be a loopback name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*LOOPBACK_NAMES, "testserver"])
