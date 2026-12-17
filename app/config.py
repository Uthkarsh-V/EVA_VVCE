"""Application configuration loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed runtime settings for E.V.A."""

    app_name: str = "E.V.A — Educational Virtual Assistant (VVCE)"
    app_version: str = "1.0.0"
    database_url: str = f"sqlite:///{(BASE_DIR / 'eva_vvce.db').as_posix()}"

    jwt_secret: str = "eva-vvce-aiml-dev-secret-key-2026-keep-safe"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    botpress_bot_id: str = ""
    botpress_webchat_url: str = ""
    botpress_webhook_secret: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgres")


@lru_cache
def get_settings() -> Settings:
    return Settings()
