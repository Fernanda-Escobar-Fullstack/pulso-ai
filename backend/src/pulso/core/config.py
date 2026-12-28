"""Read and validate settings from the environment."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Store the settings used by the API."""

    # Read optional values from the local .env file.
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # These values are safe defaults for local development.
    app_env: Literal["development", "test", "production"] = "development"
    ai_provider: Literal["gemini", "ollama"] = "gemini"
    ai_model_id: str = "gemini-3.5-flash-lite"
    ai_temperature: float = Field(default=0.2, ge=0, le=2)
    ai_max_output_tokens: int = Field(default=1024, ge=64, le=8192)
    ai_context_messages: int = Field(default=20, ge=2, le=100)
    assistant_requests_per_minute: int = Field(default=30, ge=5, le=300)
    image_max_bytes: int = Field(default=10_485_760, ge=1_048_576)
    audio_max_bytes: int = Field(default=20_971_520, ge=1_048_576)
    assistant_request_max_bytes: int = Field(default=18_874_368, ge=1_048_576)
    media_storage_path: Path = Path("data/media")
    database_url: str | None = None
    access_token_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    gemini_api_key: SecretStr | None = None

    @model_validator(mode="after")
    def validate_production_configuration(self) -> Self:
        """Check the values needed to use production mode."""
        # Local development and tests do not need real credentials.
        if self.app_env != "production":
            return self

        # Production needs a database connection address.
        if self.database_url is None or not self.database_url.strip():
            raise ValueError("DATABASE_URL is required in production")

        # Gemini needs a key when it is the selected provider.
        if self.ai_provider == "gemini" and (
            self.gemini_api_key is None
            or not self.gemini_api_key.get_secret_value().strip()
        ):
            raise ValueError("GEMINI_API_KEY is required for Gemini in production")

        # Return the settings when every check passes.
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Read settings once and reuse them during the app process."""
    # Tests can build separate settings without using this cache.
    return Settings()
