"""
config.py — Centralised configuration loaded from environment / .env file.
All other modules import from here; nothing reads os.environ directly.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Zoho CRM ──────────────────────────────────────────────────────────────
    zoho_client_id: str = Field(..., description="Zoho OAuth2 client ID")
    zoho_client_secret: str = Field(..., description="Zoho OAuth2 client secret")
    zoho_refresh_token: str = Field(..., description="Zoho OAuth2 refresh token")
    zoho_base_url: str = Field(
        default="https://www.zohoapis.com/crm/v2",
        description="Zoho CRM API base URL (region-specific)",
    )
    zoho_accounts_url: str = Field(
        default="https://accounts.zoho.com/oauth/v2/token",
        description="Zoho OAuth token endpoint",
    )

    # ── SignalHire ─────────────────────────────────────────────────────────────
    signalhire_api_key: str = Field(..., description="SignalHire API key")
    signalhire_base_url: str = Field(
        default="https://www.signalhire.com/api/v1",
        description="SignalHire API base URL",
    )

    # ── Callback server ────────────────────────────────────────────────────────
    callback_base_url: str = Field(
        ..., description="Public URL SignalHire POSTs results to"
    )
    callback_port: int = Field(default=8080, description="Local port for callback server")

    # ── Anthropic ─────────────────────────────────────────────────────────────
    anthropic_api_key: str = Field(..., description="Anthropic API key for AI snapshots")

    # ── Polling ───────────────────────────────────────────────────────────────
    poll_interval_seconds: int = Field(
        default=30, description="Seconds between Zoho polls for new records"
    )

    # ── MCP transport ─────────────────────────────────────────────────────────
    mcp_transport: str = Field(default="stdio", description="'stdio' or 'http'")
    mcp_port: int = Field(default=8000, description="Port for HTTP transport")


# Singleton — import this everywhere
settings = Settings()  # type: ignore[call-arg]
