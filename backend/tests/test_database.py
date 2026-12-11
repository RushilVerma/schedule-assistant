from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect

from app.database.base import Base
from app.database.migrate import upgrade_database
from app.database.session import make_engine

SPEC_TABLES = {
    "users",
    "preferences",
    "schedule_templates",
    "schedule_activities",
    "daily_schedules",
    "activity_logs",
    "activity_events",
    "goals",
    "trajectory_snapshots",
    "alerts",
    "conversations",
    "messages",
    "memory_entries",
    "daily_reviews",
    "weekly_reviews",
    "uploaded_documents",
    "pending_approvals",
    "audit_logs",
}


def test_migrations_create_every_table_and_match_the_models(tmp_path):
    path = tmp_path / "db.sqlite"
    upgrade_database(path)
    upgrade_database(path)  # running again is harmless

    engine = make_engine(path)
    try:
        assert SPEC_TABLES <= set(inspect(engine).get_table_names())
        with engine.connect() as connection:
            differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
        assert differences == []
    finally:
        engine.dispose()
