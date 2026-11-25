"""
Structured JSON logger with secret redaction.

Source: docs/22-observability-specification.md §1
Security: docs/08-security-specification.md §19

All log lines are structured JSON with required fields:
  timestamp, level, mission_id, correlation_id, component, message

Secret redaction is applied BEFORE any line is written or persisted.
Patterns cover API keys, bearer tokens, password-in-URL, and generic
"key=value" patterns that look like credentials.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

# ------------------------------------------------------------------ #
# Secret redaction patterns                                            #
# Applied to ALL string values before logging, per                    #
# docs/08-security-specification.md §19                               #
# ------------------------------------------------------------------ #
_REDACT_PATTERNS: list[re.Pattern[str]] = [
    # Bearer tokens / Authorization headers
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    # Groq / OpenAI-style API keys  (sk-... or gsk_...)
    re.compile(r"\b(gsk_|sk-)[A-Za-z0-9_\-]{20,}", re.IGNORECASE),
    # Generic API key = value pairs
    re.compile(r"(api[_-]?key\s*[:=]\s*)[^\s,\"'&]{8,}", re.IGNORECASE),
    # Password in URL: postgresql://user:PASSWORD@host
    re.compile(r"(://[^:@/]+:)[^@/]+(@)", re.IGNORECASE),
    # Password= in query string / config
    re.compile(r"(password\s*[:=]\s*)[^\s,\"'&]{3,}", re.IGNORECASE),
    # Token= patterns
    re.compile(r"(token\s*[:=]\s*)[^\s,\"'&]{8,}", re.IGNORECASE),
    # Authorization header value
    re.compile(r"(authorization\s*:\s*)[^\r\n,\"']{8,}", re.IGNORECASE),
]

_REDACTED = "[REDACTED]"


def _redact_match(m: re.Match[str]) -> str:
    prefix = m.group(1) if m.lastindex and m.lastindex >= 1 else ""
    suffix = m.group(2) if m.lastindex and m.lastindex >= 2 else ""
    return f"{prefix}{_REDACTED}{suffix}"


def redact(value: str) -> str:
    """Apply all redaction patterns to a string, returning the cleaned value."""
    for pattern in _REDACT_PATTERNS:
        value = pattern.sub(_redact_match, value)
    return value


def _redact_dict(obj: Any, depth: int = 0) -> Any:
    """
    Recursively redact string values inside dicts/lists.
    Depth-limited to 10 to avoid unbounded recursion on pathological inputs.
    """
    if depth > 10:
        return obj
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: _redact_dict(v, depth + 1) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_dict(item, depth + 1) for item in obj]
    return obj


class _StructuredJsonFormatter(logging.Formatter):
    """
    Formats log records as single-line JSON objects with required fields:
    timestamp, level, mission_id, correlation_id, component, message.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "component": getattr(record, "component", record.name),
            "mission_id": getattr(record, "mission_id", None),
            "correlation_id": getattr(record, "correlation_id", None),
            "message": record.getMessage(),
        }

        # Append extra structured fields if provided
        extra = getattr(record, "extra", None)
        if extra and isinstance(extra, dict):
            payload["extra"] = _redact_dict(extra)

        # Append exception info if present
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        # Redact the message itself
        payload["message"] = redact(payload["message"])

        return json.dumps(payload, default=str, ensure_ascii=False)


class NexusLogger:
    """
    Wrapper around a stdlib Logger that injects mission_id and
    correlation_id into every record via LoggerAdapter.
    """

    def __init__(
        self,
        name: str,
        mission_id: str | None = None,
        correlation_id: str | None = None,
    ) -> None:
        self._logger = logging.getLogger(name)
        self._mission_id = mission_id
        self._correlation_id = correlation_id

    def _extra(self, extra: dict[str, Any] | None) -> dict[str, Any]:
        base = {
            "mission_id": self._mission_id,
            "correlation_id": self._correlation_id,
            "component": self._logger.name,
        }
        if extra:
            base["extra"] = extra
        return base

    def debug(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._logger.debug(msg, extra=self._extra(extra), stacklevel=2)

    def info(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._logger.info(msg, extra=self._extra(extra), stacklevel=2)

    def warning(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._logger.warning(msg, extra=self._extra(extra), stacklevel=2)

    def error(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._logger.error(msg, extra=self._extra(extra), stacklevel=2)

    def critical(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._logger.critical(msg, extra=self._extra(extra), stacklevel=2)


def configure_logging(level: str = "INFO", fmt: str = "json") -> None:
    """
    Configure root logging for NEXUS.

    Call once at application startup. Uses JSON formatter by default;
    falls back to a human-readable format when fmt="text" (for local dev).
    """
    root = logging.getLogger()
    root.setLevel(getattr(logging, level, logging.INFO))

    if root.handlers:
        root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(getattr(logging, level, logging.INFO))

    if fmt == "json":
        handler.setFormatter(_StructuredJsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s"
            )
        )

    root.addHandler(handler)


def get_logger(
    name: str,
    mission_id: str | None = None,
    correlation_id: str | None = None,
) -> NexusLogger:
    """Factory: return a NexusLogger bound to the given component name."""
    return NexusLogger(name, mission_id=mission_id, correlation_id=correlation_id)
