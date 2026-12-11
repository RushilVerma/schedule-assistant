# DayFlow AI: Architecture

Source of requirements: [`../PROMPT.md`](../PROMPT.md).

## Principles

1. **The backend owns the facts.** Time, schedule state, statistics and (later) trajectory scores are computed by deterministic Python. The LLM only interprets language and explains results.
2. **The app works with no LLM.** Ollama being offline disables AI features and nothing else.
3. **Domain logic imports no framework.** `services/schedule` and `services/documents` do not import FastAPI, SQLAlchemy sessions or Ollama (the one exception is `services/schedule/repository.py`, the persistence adapter).
4. **Nothing is saved without the user seeing it first.** Imports are previewed; approval creates a new schedule version.
5. **Local only.** The server binds to `127.0.0.1`, the Ollama URL must be a loopback address, and there is no telemetry.

## Component diagram

Solid boxes exist. Dashed boxes are planned.

```mermaid
flowchart TB
    subgraph Browser["Browser: React + TypeScript"]
        Dash[Dashboard]
        Sched[Schedule: timeline, import, editor]
        Sett[Settings]
        Chat[AI Assistant]
        Ana[Analytics / History]:::planned
    end

    subgraph API["FastAPI (127.0.0.1:8000)"]
        Guard[Host + Origin guard]
        REST["REST /api/v1"]
        SSE[SSE streaming]
    end

    subgraph Domain["Deterministic domain services"]
        Clock[Clock]
        Time[Time engine]
        Docs[Document parsers]
        Valid[Schedule validation]
        Repo[Schedule repository]
        Activity[Activity tracking]
        Autonomy[Autonomy + approvals]:::planned
        Traj[Trajectory engine]:::planned
        Analytics[Analytics]:::planned
    end

    subgraph AI["AI layer"]
        Provider[ModelProvider interface]
        Ollama[Ollama adapter]
        GPU[GPU probe: nvidia-smi]
        Orchestrator[Context builder + intent extraction]
    end

    DB[(SQLite)]
    Files[(data/uploads)]
    Server[[Ollama on localhost:11434]]

    Browser --> Guard --> REST
    Sett --> SSE
    REST --> Time
    REST --> Docs --> Valid --> Repo --> DB
    Docs --> Files
    Time --> Clock
    Time --> Repo
    REST --> Provider --> Ollama --> Server
    REST --> GPU
    SSE --> Provider
    Chat --> REST --> Orchestrator --> Provider
    Orchestrator --> Activity --> DB
    REST --> Activity
    Activity -.-> Autonomy -.-> DB
    Traj -.-> DB
    Analytics -.-> DB

    classDef planned stroke-dasharray: 5 5,opacity:0.6
```

## Code layout

| Path | Responsibility |
|---|---|
| `backend/app/core` | Configuration, clock, request security |
| `backend/app/database` | Engine, sessions, Alembic migrations |
| `backend/app/models` | SQLAlchemy tables |
| `backend/app/schemas` | Pydantic request/response shapes |
| `backend/app/services/schedule` | Time engine, validation, persistence |
| `backend/app/services/documents` | PDF / XLSX / CSV parsing |
| `backend/app/services/ai` | Provider interface, Ollama adapter, GPU probe |
| `backend/app/services/settings.py` | User settings stored in `preferences` |
| `backend/app/api` | HTTP routes only; no business rules |
| `frontend/src/features` | One folder per page |
| `frontend/src/services` | API client |

## Time model

- The server is the only authority for "now". The browser clock is corrected by the offset from `GET /api/v1/time`.
- A schedule stores **wall-clock** times (`07:00`) plus a recurrence. An *occurrence* is that activity on a concrete date in the user's IANA timezone.
- All comparisons and durations are done on UTC instants, so DST days have correct lengths.
- `end <= start` means the activity crosses midnight. The occurrence **belongs to the date it starts on**, so it is one record, not two. At 02:00 the current activity can be yesterday's sleep.
- The dashboard's daily totals count only the minutes that fall inside the calendar day, and count overlapping activities once.
- A wall-clock time skipped by DST moves forward; a repeated one uses the first occurrence.
- Changing timezone keeps wall-clock times: "gym at 18:00" stays 18:00 local.

## Import flow

```mermaid
sequenceDiagram
    actor U as User
    participant UI
    participant API
    participant P as Parser
    participant DB
    U->>UI: choose file
    UI->>API: POST /schedule/import
    API->>API: check size, type, contents
    API->>P: parse bytes
    P-->>API: activities + issues
    API->>DB: uploaded_documents (status=previewed)
    API-->>UI: preview (schedule unchanged)
    U->>UI: edit rows, approve
    UI->>API: POST /schedule/import/{id}/confirm
    API->>API: validate again
    API->>DB: new template + activities + audit log (one transaction)
    API-->>UI: active schedule
```

## Three schedule records

| Record | Tables | Rule |
|---|---|---|
| Original | `schedule_templates`, `schedule_activities` | Never edited in place. Every save creates a new version; old ones can be reactivated. |
| Adjusted | `daily_schedules` | Per-date changes (Phase 3). |
| Actual | `activity_logs`, `activity_events` | What happened (Phase 2). Never deleted automatically. |

## Security

- Bound to `127.0.0.1`. Requests with a non-local `Host` header are rejected (DNS rebinding).
- State-changing requests from a foreign `Origin` are rejected, so a website you visit cannot post to the app.
- Uploads: 5 MB limit, extension and content checks, zip-bomb check for XLSX, page/row/cell limits, random stored filenames.
- Imported text is data. Activity names reach the model as part of today's schedule, so a hostile file could try to steer a reply. Model output is validated against a schema and can only record or ask: it cannot edit the schedule, delete anything or run anything, and every record can be undone.
- The Ollama URL setting accepts loopback hosts only, and the HTTP client ignores proxy environment variables.

## AI layer

`ModelProvider` exposes: version, installed models, loaded models, streaming chat, and a JSON reply constrained to a schema. The Ollama adapter implements it; nothing else in the app knows Ollama's wire format. Model name, context length, temperature and CPU/auto device are user settings.

A chat message takes two model calls. The first only classifies it into JSON. Python then decides what to record: it matches the activity, and takes times, durations and percentages from the user's own text, ignoring any the model made up. The second call writes the reply from facts computed at that moment. If the first call is unsure, the question is returned without a second call.

GPU facts come from `nvidia-smi` and are optional: with no NVIDIA tool the app just reports "no GPU information".
