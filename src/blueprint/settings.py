"""Runtime configuration, read from ``BLUEPRINT_*`` environment variables or a .env file."""

from __future__ import annotations

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BLUEPRINT_", env_file=".env", extra="ignore")

    workspace: Path = Path("specs")
    """Folder holding the specification files."""

    data_dir: Path = Path(".blueprint")
    """Folder for data that is not a specification, such as waitlist sign-ups."""

    landing: bool = True
    """Serve the product page at '/'. Set to false to open the app there instead."""

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    """Browser origins allowed to call the API (the Next.js dev server by default)."""

    max_request_bytes: int = 1_000_000
    """Requests with a larger body are rejected with 413."""

    ui_dir: Path | None = None
    """Built editor to serve at '/'. Defaults to frontend/out (the Next.js export) if it exists."""

    llm_base_url: str = "https://api.openai.com/v1"
    """Any OpenAI-compatible endpoint: a hosted provider, Ollama, LM Studio, vLLM..."""

    llm_model: str | None = None
    """Model name. The assistant stays disabled until this is set."""

    llm_api_key: SecretStr | None = None
    """API key, if the endpoint needs one. Never logged or returned by the API."""

    llm_timeout: float = 120.0
    llm_json_mode: bool = True
    """Ask for JSON output (response_format). Turn off for servers that reject it."""

    llm_max_attempts: int = 3
    """How many draft/repair rounds the assistant may use."""

    # --- Hosted mode (Supabase) -------------------------------------------------

    database_url: SecretStr | None = None
    """Postgres connection string. On Supabase, use the pooler URL (port 6543)."""

    supabase_url: str | None = None
    """Project URL, e.g. https://abcd.supabase.co. Required with a database."""

    supabase_publishable_key: str | None = None
    """The public (anon or publishable) key the browser uses to sign in. Not a secret."""

    supabase_jwt_secret: SecretStr | None = None
    """Legacy shared JWT secret. Leave unset to verify tokens with the project's public keys."""

    public_url: str = "http://127.0.0.1:8000"
    """Where users reach this server; used in invitation and checkout links."""

    # --- Billing (Stripe) ----------------------------------------------------------

    stripe_secret_key: SecretStr | None = None
    """Secret API key. Billing, and the free plan's limits, apply only when all three
    Stripe settings are set; a hosted server without them has no limits."""

    stripe_webhook_secret: SecretStr | None = None
    """Signing secret of the webhook endpoint (whsec_...)."""

    stripe_price_team: str | None = None
    """Recurring per-seat price of the Team plan (price_...)."""

    @property
    def hosted(self) -> bool:
        return self.database_url is not None

    def resolved_ui_dir(self) -> Path | None:
        candidate = self.ui_dir or Path("frontend/out")
        return candidate if (candidate / "index.html").is_file() else None
