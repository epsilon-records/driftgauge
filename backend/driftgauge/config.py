from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from DRIFTGAUGE_* environment variables."""

    model_config = SettingsConfigDict(env_prefix="DRIFTGAUGE_")

    # Connection used by the API. Must be the low-privilege role so row-level security applies.
    database_url: str
    # Base64 of 32 random bytes. Wraps per-user data keys; never logged.
    master_key: str
    cookie_secure: bool = True
    session_hours: int = 12
    # Optional LLM analysis. Off by default and additionally gated by a separate consent.
    llm_enabled: bool = False
    # Demo mode seeds one synthetic account and serves a synthetic sample export.
    demo_mode: bool = False
    # Epsilon ID (Clerk). The publishable key is public; no Clerk secret is needed here
    # because session tokens are checked against the instance's published signing keys.
    clerk_publishable_key: str = ""
    # Optional override; otherwise derived from the publishable key.
    clerk_issuer: str = ""
    # Comma-separated origins allowed to present browser session tokens.
    clerk_authorized_parties: str = ""
    max_demo_sandboxes: int = 200
    max_import_bytes: int = 20_000_000
    max_import_items: int = 50_000
    policy_version: str = "2026-12-26"
    log_level: str = "INFO"

    @property
    def authorized_parties(self) -> set[str]:
        return {p.strip().rstrip("/") for p in self.clerk_authorized_parties.split(",")
                if p.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
