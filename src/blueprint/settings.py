"""Runtime configuration, read from ``BLUEPRINT_*`` environment variables or a .env file."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BLUEPRINT_", env_file=".env", extra="ignore")

    workspace: Path = Path("specs")
    """Folder holding the specification files."""

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    """Browser origins allowed to call the API (the Vite dev server by default)."""

    max_request_bytes: int = 1_000_000
    """Requests with a larger body are rejected with 413."""

    ui_dir: Path | None = None
    """Built frontend to serve at '/'. Defaults to frontend/dist when it exists."""

    def resolved_ui_dir(self) -> Path | None:
        candidate = self.ui_dir or Path("frontend/dist")
        return candidate if (candidate / "index.html").is_file() else None
