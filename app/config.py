"""All settings come from environment variables (or the .env file). Nothing secret is in code."""
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    ai_provider: str = "demo"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.8-flash"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-6-luna"
    ai_timeout_seconds: int = 30

    database_url: SecretStr = SecretStr("")
    database_admin_url: SecretStr = SecretStr("")
    query_timeout_ms: int = 5000
    max_rows: int = 500

    api_url: str = "http://127.0.0.1:8000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
