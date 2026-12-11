# DayFlow AI

A schedule-aware personal manager that runs entirely on your computer, using Ollama for the AI parts.

**Status: Phases 1 and 2 of 6, plus the day-rearranging part of Phase 3.** The full specification is in [`PROMPT.md`](PROMPT.md).

| Works now | Not built yet |
|---|---|
| Import a schedule from PDF, Excel or CSV, review it, approve it | Approval prompts, drag-and-drop timeline (Phase 3) |
| Type or edit a schedule by hand; earlier versions are kept | Moving something to another day (Phase 3) |
| **Chat** (the home screen): tell it what you did and it records it | Changing your saved schedule by chat |
| It rearranges the rest of your day when things slip | Trajectory warnings (Phase 4) |
| Dashboard beside the chat: live clock, current and next activity, today's list | Reviews and analytics (Phase 5) |
| Done and Skip buttons, which work with Ollama closed | Backup and restore (Phase 6) |
| Windows pop-up reminders for your activities | Custom reminders typed in chat |
| Download your schedule, progress and history as Excel | |
| Choose an Ollama model, see GPU memory, run a speed test | |

> The chat is tested with a stand-in model and has been tried on only a few messages with `qwen3.5:4b`. How often the model misreads you has not been measured; see [Check the model](#check-the-model).

## Start

Double-click **`start.cmd`**, or in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

The first run installs dependencies. After that it opens <http://127.0.0.1:8000>. Press `Ctrl+C` in the window to stop.

Needs Python 3.12+, Node 22.12+ (a copy in `..\tools\` is used if present) and, for AI features, [Ollama](https://ollama.com) with a model:

```powershell
ollama pull qwen3.5:4b
```

## First use

1. Open **Schedule → Import** and drop in your file. To try it first, use one from [`samples/`](samples/) (made-up data).
2. Check the preview. Guessed values, such as a missing end time, are flagged. Press **Approve and save**.
3. Open **Chat**. The dashboard beside it now follows your day (in a narrow window it sits below).
4. Tell it what is happening.

## Talking to the assistant

Say what happened. You do not need to press Done yourself.

| You type | What happens |
|---|---|
| `finished my workout` | Marked done. No time is recorded, because you did not say one |
| `applied to all those jobs` | Job search is marked done |
| `skipping the gym` | Marked skipped |
| `I woke up at 11` | Wake up is recorded, and what you slept through gets a new time |
| `I was gaming till 2.30` | Recorded as gaming, and the rest of today is rearranged |
| `what should I do now?` | Shows what is on now and what comes after |

Each record has an **Undo** link. If it is not sure what you mean, it asks instead of guessing. The model only interprets your words: times and durations are taken from what you actually typed, and the app itself writes what it recorded or moved.

## When your day goes off track

| You type | What happens |
|---|---|
| `rearrange my day` (also a button) | Fits what you missed back into the time left |
| `I'm running 30 minutes late` | Pushes everything back |
| `move my walk to 8pm` | Moves it and makes room around it |
| `I'll do networking later` | Moves it later today |
| `move gym to tomorrow` | Takes it off today. It is not added to tomorrow yet |
| `undo` | Takes back what your last message did |
| `undo workout` | Takes back the latest record for that |
| `reset my schedule` | Puts today back on your saved times |

The rules it follows:

- Sleep and anything marked **fixed** never move.
- If everything no longer fits before bedtime, low-priority time goes first, then breaks and buffers, then medium-priority blocks and meals get shorter or are dropped.
- High-priority activities may be shortened but are never dropped. If there is no room, it tells you.
- Only today changes. Your saved schedule stays as it is.

## Reminders

Windows shows a pop-up 5 minutes before each scheduled activity, such as **Gym in 5 min**. Click it to open DayFlow. You get no reminder for something you have already marked done or skipped.

- They need DayFlow running (the window `start.cmd` opens). The browser can be closed.
- **Settings → Reminders** changes how early they come or turns them off, and has a **Send a test pop-up** button.
- Windows may hold pop-ups back during full-screen games or Do Not Disturb. They wait in the notification centre.

## Downloading

**Schedule → Download** gives you:

- An Excel file with four tabs: your **Schedule**, **Today**'s progress, the **History** of everything recorded, and your **Chat**. You can import this file again to restore the schedule (only the schedule, not the history).
- The file you originally imported, unchanged.

## Importing a file

File layouts that work:

- A table with `Activity`, `Start`, `End` columns. `Category`, `Priority`, `Days` and `Notes` are optional.
- A weekly grid: a `Time` column and one column per weekday.
- In a PDF, plain lines such as `07:00 Wake up`.

Scanned (image-only) PDFs are not supported yet.

## About your GPU

`qwen3.5:4b` needs at least 3.1 GB of a 4 GB card. While a game or stream is running it will spill onto the CPU and slow down. Settings shows free GPU memory, and has a **Run on CPU only** switch and a **Run test** button to measure speed. `qwen3.5:2b` is the smaller alternative.

## Check the model

With games and streams closed:

```powershell
cd backend; .venv\Scripts\python.exe eval_intents.py
```

It sends 14 example messages to your model and shows which ones it understood and how long each took. Add `--cpu` to leave the GPU alone, or `--model qwen3.5:2b` to compare. It uses a made-up schedule and saves nothing.

## Your data

Everything is in the `data/` folder (database and uploaded files). To back it up, stop DayFlow and copy that folder. The app listens only on your own computer and sends nothing anywhere.

## Development

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1   # all tests and the type check
```

For live reload, run these in two terminals and open <http://127.0.0.1:5173>:

```powershell
cd backend; .venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload --port 8000
```

```powershell
cd frontend; npm run dev
```

After changing a database model, create a migration from `backend/`:

```powershell
.venv\Scripts\alembic.exe revision --autogenerate -m "describe the change"
```

Design documents: [architecture](docs/ARCHITECTURE.md) · [database](docs/DATABASE.md) · [API](docs/API.md) · [plan and milestones](docs/PLAN.md)
