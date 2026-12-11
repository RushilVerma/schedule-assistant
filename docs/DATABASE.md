# DayFlow AI: Database

SQLite at `data/dayflow.db`, managed by Alembic (`backend/app/database/migrations`). Migrations run automatically at startup. Timestamps are stored in UTC. Foreign keys are enforced.

The first migration creates the original schema; the second adds `plan_changes`. The "Used from" column shows when the application starts writing each table.

## ER diagram

```mermaid
erDiagram
    users ||--o{ preferences : has
    users ||--o{ uploaded_documents : uploads
    users ||--o{ schedule_templates : owns
    uploaded_documents |o--o{ schedule_templates : "source of"
    schedule_templates ||--o{ schedule_activities : contains
    schedule_templates |o--o{ daily_schedules : "instantiated as"
    users ||--o{ daily_schedules : has
    daily_schedules |o--o{ activity_logs : groups
    schedule_activities |o--o{ activity_logs : "planned by"
    users ||--o{ activity_logs : records
    activity_logs ||--o{ activity_events : "history of"
    users ||--o{ goals : sets
    users ||--o{ trajectory_snapshots : has
    trajectory_snapshots |o--o{ alerts : raises
    users ||--o{ alerts : receives
    users ||--o{ conversations : starts
    conversations ||--o{ messages : contains
    users ||--o{ memory_entries : has
    users ||--o{ daily_reviews : gets
    users ||--o{ weekly_reviews : gets
    users ||--o{ pending_approvals : decides
    users ||--o{ plan_changes : has
    users ||--o{ audit_logs : "audited by"

    users {
        int id PK
        string display_name
    }
    preferences {
        int id PK
        int user_id FK
        string key "unique per user"
        json value
    }
    uploaded_documents {
        int id PK
        string original_name
        string stored_name
        string file_type
        int size_bytes
        string sha256
        string status "previewed, confirmed, discarded"
    }
    schedule_templates {
        int id PK
        string name
        string source "pdf, xlsx, csv, manual"
        int document_id FK
        bool is_active "at most one per user"
    }
    schedule_activities {
        int id PK
        int template_id FK
        string name
        string category
        time start_time
        time end_time
        string priority "low, medium, high"
        string flexibility "fixed, flexible"
        string recurrence "daily, weekdays, weekends, mon..sun list, or date"
        string description
        string notes
        int position
    }
    daily_schedules {
        int id PK
        date schedule_date
        string variant "original, adjusted"
        string timezone
        int template_id FK
    }
    activity_logs {
        int id PK
        date schedule_date
        string name
        string status
        datetime planned_start
        datetime planned_end
        datetime actual_start "null when not reported"
        datetime actual_end "null when not reported"
        int duration_minutes
    }
    activity_events {
        int id PK
        int activity_log_id FK
        string event_type
        datetime occurred_at "null when time unknown"
        string source "manual, chat, system"
        json payload
    }
    goals {
        int id PK
        string title
        string status
        date target_date
    }
    trajectory_snapshots {
        int id PK
        date schedule_date
        string severity
        float score
        json details
    }
    alerts {
        int id PK
        string severity
        string reason
        json evidence
        string recommended_action
        bool recoverable
    }
    conversations {
        int id PK
        string title
    }
    messages {
        int id PK
        string role
        string content
        string model
    }
    memory_entries {
        int id PK
        string kind
        string content
        string source "user, observed, ai_suggested"
        bool confirmed "false until the user confirms"
    }
    daily_reviews {
        int id PK
        date review_date "unique per user"
        string assessment
        json stats
    }
    weekly_reviews {
        int id PK
        date week_start "unique per user"
        json stats
    }
    plan_changes {
        int id PK
        date schedule_date
        json moves "new times; null start means dropped that day"
        string summary
        int message_id "chat message that caused it"
        bool undone
    }
    pending_approvals {
        int id PK
        string action_type
        json previous_value
        json proposed_value
        string reason
        string expected_impact
        string status
    }
    audit_logs {
        int id PK
        string actor "user, system, ai"
        string action
        string entity_type
        int entity_id
        json details
    }
```

## Used from

| Phase | Tables |
|---|---|
| 1 | `users`, `preferences`, `uploaded_documents`, `schedule_templates`, `schedule_activities`, `audit_logs` |
| 2 | `activity_logs`, `activity_events`, `conversations`, `messages` |
| 3 | `plan_changes` (in use), `daily_schedules`, `pending_approvals` |
| 4 | `trajectory_snapshots`, `alerts` |
| 5 | `goals`, `memory_entries`, `daily_reviews`, `weekly_reviews` |

## Rules

- `activity_logs.schedule_activity_id` is `SET NULL` on delete, so history outlives schedule changes.
- A partial unique index allows only one active template per user.
- `actual_start` / `actual_end` / `occurred_at` are nullable on purpose: an unknown time stays unknown.
