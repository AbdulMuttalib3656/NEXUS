"""Unit tests for structured logging and secret redaction."""

import json
import logging

from app.observability.logger import _StructuredJsonFormatter, redact


def test_redact_patterns():
    # Groq API key
    assert redact("API key is gsk_abcdef1234567890abcdef123456") == "API key is gsk_[REDACTED]"

    # OpenAI API key
    assert redact("sk-abcdefghijklmnopqrstuvwxyz1234") == "sk-[REDACTED]"

    # Bearer token
    assert redact("Bearer mysecrettoken123456789") == "Bearer [REDACTED]"

    # Password in database URL
    assert (
        redact("postgresql://nexus_user:supersecretpass@db.internal:5432/nexus")
        == "postgresql://nexus_user:[REDACTED]@db.internal:5432/nexus"
    )

    # Password parameter
    assert redact("password=super_secret_password_here") == "password=[REDACTED]"


def test_structured_json_formatter():
    formatter = _StructuredJsonFormatter()
    record = logging.LogRecord(
        name="nexus.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Connecting with key gsk_1234567890abcdef1234567890",
        args=(),
        exc_info=None,
    )
    record.mission_id = "m-99"
    record.correlation_id = "c-123"
    record.extra = {"api_key: secret_api_key_12345": "value"}

    formatted = formatter.format(record)
    data = json.loads(formatted)

    assert data["level"] == "INFO"
    assert data["component"] == "nexus.test"
    assert data["mission_id"] == "m-99"
    assert data["correlation_id"] == "c-123"
    assert "gsk_[REDACTED]" in data["message"]
    assert "gsk_1234567890abcdef1234567890" not in data["message"]
    assert "timestamp" in data
