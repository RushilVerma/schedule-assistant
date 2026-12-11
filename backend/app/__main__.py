"""`python -m app` starts DayFlow on this computer only."""

import sys

import uvicorn

from app.core.config import AppConfig
from app.main import create_app
from app.services.notify import WindowsNotifier


def main() -> None:
    config = AppConfig()
    notifier = None
    if config.notifications and sys.platform == "win32":
        notifier = WindowsNotifier(f"http://127.0.0.1:{config.port}")
    app = create_app(config, notifier=notifier)
    uvicorn.run(app, host="127.0.0.1", port=config.port)


if __name__ == "__main__":
    main()
