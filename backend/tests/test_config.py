"""Check that configuration values are validated correctly."""

import pytest
from pydantic import SecretStr, ValidationError

from pulso.core.config import Settings


def test_local_settings_need_no_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow local development without database or API credentials."""
    # Remove real values to keep the test independent of the computer.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Ignore the local .env file during this check.
    settings = Settings(
        app_env="development",
    )
    assert settings.app_env == "development"
    assert settings.database_url is None


def test_invalid_environment_is_rejected() -> None:
    """Reject an unsupported environment name."""
    # Only supported environment names should pass validation.
    with pytest.raises(ValidationError):
        Settings.model_validate({"app_env": "staging"})


def test_production_rejects_missing_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Require a database address in production mode."""
    # Remove a possible database address from the computer.
    monkeypatch.delenv("DATABASE_URL", raising=False)

    # Production settings must fail when the database address is missing.
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            app_env="production",
            gemini_api_key=SecretStr("fake_test_key"),
        )


def test_production_rejects_missing_gemini_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Require a Gemini key when Gemini is selected in production."""
    # Remove a possible Gemini key from the computer.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Production settings must fail without the selected provider's key.
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://user:pass@localhost/db",
        )


def test_production_accepts_required_settings() -> None:
    """Accept valid values and keep secrets hidden in text output."""
    # Use fake secrets that are safe for tests.
    settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://user:pass@localhost/db",
        gemini_api_key=SecretStr("fake_test_key"),
    )

    # Verify the configuration without printing the secret value.
    assert settings.app_env == "production"
    assert "fake_test_key" not in repr(settings)


def test_production_allows_other_provider_without_gemini_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not require a Gemini key for another AI provider."""
    # Remove a possible Gemini key from the computer.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Another provider should not require a Gemini key.
    settings = Settings(
        app_env="production",
        ai_provider="ollama",
        database_url="postgresql+psycopg://user:pass@localhost/db",
    )
    assert settings.ai_provider == "ollama"
