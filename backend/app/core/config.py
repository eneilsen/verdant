"""Application settings, loaded from environment / .env.

Secrets (controller password, OAuth client secrets) live in .env, which is
git-ignored. See .env.example for the template.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- app ---
    app_name: str = "Verdant"
    secret_key: str = Field(
        default="change-me-in-production",
        description="Signs session cookies. Generate a random value for real use.",
    )
    timezone: str = Field(default="America/Denver", description="IANA tz for schedules")

    # --- database ---
    database_url: str = "sqlite:///./verdant.db"

    # --- controller (ESP-TM2 over LAN) ---
    controller_host: str | None = Field(
        default=None, description="Controller LAN IP/hostname, e.g. 192.168.1.50"
    )
    controller_password: str | None = Field(
        default=None, description="LNK module device password set in the Rain Bird app"
    )
    controller_poll_seconds: int = Field(
        default=30, description="How often to poll live status (keep modest; see client)"
    )

    # --- OAuth (OpenID Connect) ---
    google_client_id: str | None = None
    google_client_secret: str | None = None
    apple_client_id: str | None = None       # Services ID
    apple_team_id: str | None = None
    apple_key_id: str | None = None
    apple_private_key: str | None = None      # contents of the .p8, or a path
    oauth_redirect_base: str = Field(
        default="http://localhost:8000",
        description="Public base URL for OAuth callbacks",
    )

    # --- features ---
    usage_tracking_enabled: bool = True       # analytics/water-usage is opt-in
    demo_mode: bool = Field(
        default=False,
        description="Use an in-memory fake controller (no hardware needed)",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
