from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env file."""

    app_name: str = "ApplyBol API"
    app_version: str = "0.1.0"
    environment: str = "development"

    # Defaults to SQLite for zero-friction local dev; override with MySQL in Docker/prod:
    # mysql+pymysql://applybol:applybol_pass@mysql:3306/applybol
    database_url: str = "sqlite:///./applybol.db"

    # ASR provider: "mock" | "groq" | "faster_whisper"
    asr_provider: str = "mock"
    groq_api_key: str | None = None
    groq_asr_model: str = "whisper-large-v3-turbo"
    whisper_model_size: str = "small"

    # LLM provider for structured profile extraction: "mock" | "groq" | "openai"
    llm_provider: str = "mock"
    llm_api_key: str | None = None
    llm_model: str = "llama-3.3-70b-versatile"
    llm_base_url: str = "https://api.groq.com/openai/v1"

    cors_origins: list[str] = ["*"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
