from pathlib import Path

from alembic import command
from alembic.config import Config

from app.database.session import database_url

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def alembic_config(database_path: Path) -> Config:
    config = Config()
    config.set_main_option("script_location", MIGRATIONS_DIR.as_posix())
    config.set_main_option("sqlalchemy.url", database_url(database_path).replace("%", "%%"))
    return config


def upgrade_database(database_path: Path) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(database_path), "head")
