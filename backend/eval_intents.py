"""Measures how well the installed model understands everyday messages.

    .venv\\Scripts\\python eval_intents.py          (uses the GPU as Ollama sees fit)
    .venv\\Scripts\\python eval_intents.py --cpu    (leaves the GPU alone, slower)

Uses a made-up schedule and saves nothing. What counts is what would be recorded.
"""

import argparse
import statistics
import time
from datetime import datetime, time as clock_time
from zoneinfo import ZoneInfo

from app.core.config import AppConfig
from app.services.ai.ollama import OllamaProvider
from app.services.ai.provider import GenerationOptions, ProviderError
from app.services.chat.apply import HAPPENED, STATUS_FOR_INTENT
from app.services.chat.matching import find_occurrence
from app.services.chat.understand import (
    SCHEMA,
    UnreadableReply,
    extraction_messages,
    parse_interpretation,
)
from app.services.schedule.time_engine import ActivitySpec, occurrences_on

TZ = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 11, 14, 0, tzinfo=TZ)
SCHEDULE = [
    ("Wake up", "07:00", "07:15"),
    ("Gym", "07:15", "08:30"),
    ("Coding practice", "08:45", "09:30"),
    ("HLD study", "09:30", "11:00"),
    ("Lunch", "12:30", "13:15"),
    ("Job search", "13:30", "15:00"),
    ("Project work", "15:00", "18:00"),
    ("Evening walk", "18:30", "19:15"),
    ("Streaming", "21:00", "22:30"),
]
# message, what should be recorded as (status, scheduled block or None if off-schedule)
CASES = [
    ("I woke up at 9", [("completed", "Wake up")]),
    ("finished my gym session", [("completed", "Gym")]),
    ("I solved two coding problems", [("completed", "Coding practice")]),
    ("not going to the gym today", [("skipped", "Gym")]),
    ("I'll do the job applications tomorrow", [("postponed", "Job search")]),
    ("only got half of the HLD study done", [("partial", "HLD study")]),
    ("starting my project work now", [("in_progress", "Project work")]),
    ("I played Valorant for an hour", [("completed", None)]),
    ("did the gym but skipped lunch", [("completed", "Gym"), ("skipped", "Lunch")]),
    ("had lunch", [("completed", "Lunch")]),
    ("what should I do now?", []),
    ("hey, how's it going?", []),
    ("can you move my walk to 8pm?", []),
    ("should I skip the gym tomorrow?", []),
]


def recorded(message, interpretation, occurrences):
    results = []
    for update in interpretation.updates:
        status = STATUS_FOR_INTENT.get(update.intent)
        if not status or update.requires_confirmation or update.confidence < 0.4:
            continue
        found = find_occurrence(
            update.activity_name, message, occurrences, NOW, status in HAPPENED
        )
        results.append((status, found.activity.name if found else None))
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--model")
    args = parser.parse_args()

    config = AppConfig()
    model = args.model or config.default_model
    provider = OllamaProvider(config.ollama_url)
    options = GenerationOptions(config.default_num_ctx, 0.0, args.cpu, 600)
    specs = [
        ActivitySpec(
            i,
            name,
            "other",
            clock_time.fromisoformat(start),
            clock_time.fromisoformat(end),
            "medium",
            "flexible",
            "daily",
        )
        for i, (name, start, end) in enumerate(SCHEDULE, start=1)
    ]
    occurrences = occurrences_on(specs, NOW.date(), TZ)
    lines = "\n".join(f"- {start}-{end} {name}" for name, start, end in SCHEDULE)

    correct, seconds = 0, []
    for message, expected in CASES:
        started = time.monotonic()
        try:
            raw = provider.complete_json(
                model, extraction_messages(lines, "14:00", message), SCHEMA, options
            )
            got = recorded(message, parse_interpretation(raw), occurrences)
        except UnreadableReply:
            got = "unreadable reply"
        except ProviderError as exc:
            raise SystemExit(f"Could not use the model: {exc}") from None
        seconds.append(time.monotonic() - started)
        ok = got != "unreadable reply" and sorted(got, key=str) == sorted(expected, key=str)
        correct += ok
        print(f"{'ok  ' if ok else 'MISS'} {seconds[-1]:5.1f}s  {message}")
        if not ok:
            print(f"             expected {expected}\n             got      {got}")

    print(
        f"\n{model}: {correct}/{len(CASES)} correct. "
        f"First call {seconds[0]:.1f}s, typical {statistics.median(seconds[1:]):.1f}s."
    )


if __name__ == "__main__":
    main()
