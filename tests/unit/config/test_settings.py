"""Unit tests for Settings configuration."""

import pytest
from pydantic import ValidationError

from app.config.settings import Settings


def test_settings_valid_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/nexus_test")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_12345678901234567890")
    monkeypatch.setenv("NEXUS_API_KEY", "test_nexus_api_key_12345")
    monkeypatch.setenv("EXEC_CPU_LIMIT", "2.0")
    monkeypatch.setenv("EXEC_MEMORY_LIMIT_MB", "1024")

    # Invalidate cached settings if any
    settings = Settings(_env_file=None)
    assert settings.database_url.get_secret_value() == "postgresql://user:pass@localhost:5432/nexus_test"
    assert settings.groq_api_key.get_secret_value() == "gsk_test_12345678901234567890"
    assert settings.nexus_api_key.get_secret_value() == "test_nexus_api_key_12345"
    assert settings.exec_cpu_limit == 2.0
    assert settings.exec_memory_limit_mb == 1024

    # Verify repr does not leak secret values
    repr_str = repr(settings)
    assert "gsk_test" not in repr_str
    assert "test_nexus_api_key" not in repr_str
    assert "pass@" not in repr_str


def test_settings_missing_required_fields(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("NEXUS_API_KEY", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_invalid_limits(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/db")
    monkeypatch.setenv("GROQ_API_KEY", "key")
    monkeypatch.setenv("NEXUS_API_KEY", "key")

    # Too high CPU limit
    monkeypatch.setenv("EXEC_CPU_LIMIT", "32.0")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)

    # Too high memory limit
    monkeypatch.setenv("EXEC_CPU_LIMIT", "2.0")
    monkeypatch.setenv("EXEC_MEMORY_LIMIT_MB", "65536")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
