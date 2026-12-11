"""Windows pop-up notifications, using only what Windows already has."""

import logging
import os
import subprocess
from pathlib import Path
from typing import Protocol

SCRIPT = Path(__file__).with_name("toast.ps1")
TURNED_OFF = 3  # exit code from the script

log = logging.getLogger("uvicorn.error")


class NotificationError(Exception):
    pass


class Notifier(Protocol):
    def show(self, title: str, body: str) -> None: ...


class WindowsNotifier:
    def __init__(self, link: str) -> None:
        self.link = link  # opened when the notification is clicked

    def show(self, title: str, body: str) -> None:
        command = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT),
        ]
        # The text goes through the environment, never the command line.
        environment = {
            **os.environ,
            "DAYFLOW_TOAST_TITLE": title,
            "DAYFLOW_TOAST_BODY": body,
            "DAYFLOW_TOAST_LINK": self.link,
        }
        try:
            result = subprocess.run(
                command,
                env=environment,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise NotificationError("Windows could not show the notification.") from error
        if result.returncode == TURNED_OFF:
            raise NotificationError(
                "Notifications are turned off for DayFlow. Turn them on in Windows Settings, "
                "under System, then Notifications."
            )
        if result.returncode != 0:
            log.warning("Notification failed: %s", result.stderr.strip())
            raise NotificationError("Windows could not show the notification.")
