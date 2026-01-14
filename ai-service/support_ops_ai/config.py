"""Configuration management for Support Triage AI Service."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Any, Optional
import os


class Settings(BaseSettings):
    """Application settings loaded from environment."""

    # App
    app_name: str = "Support Triage AI Service"
    debug: bool = False
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql://support_ops:support_ops_dev@localhost:5433/support_ops"
    database_host: str = "localhost"
    database_port: int = 5433
    database_user: str = "support_ops"
    database_password: str = "support_ops_dev"
    database_name: str = "support_ops"

    # Redis (Celery broker)
    redis_url: str = "redis://localhost:6379/0"

    # OpenAI (and compatible APIs)
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # Freshdesk
    freshdesk_domain: str = ""
    freshdesk_api_key: str = ""
    freshdesk_webhook_secret: Optional[str] = None

    # HubSpot
    hubspot_access_token: str = ""
    hubspot_portal_id: str = ""

    # Gmail / Email
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_token: str = ""

    # Slack
    slack_bot_token: str = ""
    slack_signing_secret: str = ""

    # Auth
    jwt_secret: str = "your-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"

    # CORS
    cors_origins: list[str] = ["http://localhost:3000"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="allow",
    )


# Global settings instance
settings = Settings()


def get_freshdesk_url() -> str:
    """Get Freshdesk API URL from domain."""
    domain = settings.freshdesk_domain
    if not domain:
        return ""
    # Ensure no trailing slash and proper format
    domain = domain.strip().rstrip("/")
    if "freshdesk.com" not in domain:
        domain = f"{domain}.freshdesk.com"
    return f"https://{domain}/api/v2"


def get_openai_client_kwargs() -> dict[str, str]:
    """Get kwargs for OpenAI client initialization."""
    return {
        "api_key": settings.openai_api_key,
        "base_url": settings.openai_base_url,
    }
