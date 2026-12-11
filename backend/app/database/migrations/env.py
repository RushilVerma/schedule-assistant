from alembic import context
from sqlalchemy import create_engine, pool

from app.database.base import Base, UTCDateTime
from app.models import *  # noqa: F401,F403  (registers every table on Base.metadata)

config = context.config


def render_item(type_, obj, autogen_context):
    # Migrations should not import application types.
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime()"
    return False


def run_migrations() -> None:
    engine = create_engine(config.get_main_option("sqlalchemy.url"), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            render_as_batch=True,
            render_item=render_item,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations()
