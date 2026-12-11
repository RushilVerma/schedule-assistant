"""Process-level configuration. User-editable settings live in the database."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DAYFLOW_", env_file=PROJECT_ROOT / ".env", extra="ignore"
    )

    data_dir: Path = PROJECT_ROOT / "data"
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"
    port: int = 8000
    dev_port: int = 5173

    # Defaults for the user settings, used until the user changes them.
    ollama_url: str = "http://127.0.0.1:11434"
    default_model: str = "qwen3.5:4b"
    default_num_ctx: int = 4096
    default_temperature: float = 0.4

    max_upload_bytes: int = 5 * 1024 * 1024
    notifications: bool = True  # false means no pop-up is ever shown

    @property
    def database_path(self) -> Path:
        return self.data_dir / "dayflow.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"
