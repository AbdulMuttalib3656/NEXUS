"""
HTTP tool — localhost-restricted outbound HTTP calls.

Source: docs/14-tool-execution-specification.md §HTTP/API client
Security: docs/08-security-specification.md §8

Security controls:
  - URL restricted to localhost/127.0.0.1/::1 by default
  - External URLs rejected unless exec_http_allow_external=True in settings
  - 10-second timeout enforced via httpx async client
  - Non-2xx or timeout → Evidence (not raw exception)
  - Request/response bodies redacted for secret patterns before logging
"""

from __future__ import annotations

import time
from urllib.parse import urlparse

import httpx

from app.models.tool import Evidence, EvidenceKind, ToolInput, ToolOutput
from app.observability.logger import get_logger, redact

_log = get_logger("app.tools.http")

_HTTP_TIMEOUT_SECONDS = 10

# Hostnames considered "localhost" for the localhost-only restriction
_LOCALHOST_HOSTS: frozenset[str] = frozenset({
    "localhost",
    "127.0.0.1",
    "::1",
    "[::1]",
})

_ALLOWED_METHODS: frozenset[str] = frozenset({"GET", "POST", "PUT", "DELETE", "HEAD", "PATCH"})


def _is_localhost(url: str) -> bool:
    """Return True if the URL's host resolves to a localhost address."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().strip("[]")
        return host in _LOCALHOST_HOSTS
    except Exception:  # noqa: BLE001
        return False


class HTTPTool:
    """
    Localhost-restricted HTTP client tool.

    By default only localhost/127.0.0.1 URLs are allowed.
    External URLs are rejected with a structured ToolOutput(success=False).
    """

    name = "http"

    def __init__(self, allow_external: bool = False) -> None:
        """
        allow_external: if True, external URLs are permitted.
        In V1 this should always be False (localhost-only).
        Controlled via settings.exec_http_allow_external.
        """
        self._allow_external = allow_external

    async def execute(self, inp: ToolInput) -> ToolOutput:
        start_ms = int(time.monotonic() * 1000)
        method = inp.arguments.get("method", "GET").upper()
        url = inp.arguments.get("url", "")
        headers = inp.arguments.get("headers", {})
        body = inp.arguments.get("body", None)

        if not url:
            return ToolOutput(success=False, error="url is required in arguments")

        if method not in _ALLOWED_METHODS:
            return ToolOutput(
                success=False,
                error=f"HTTP method '{method}' not allowed; must be one of {sorted(_ALLOWED_METHODS)}",
            )

        # Locality check — enforced before any network call
        if not self._allow_external and not _is_localhost(url):
            _log.warning(
                f"SECURITY: HTTP request to non-localhost URL rejected: {url[:100]}",
                extra={
                    "mission_id": inp.mission_id,
                    "url": url[:100],
                    "security_event": True,
                },
            )
            return ToolOutput(
                success=False,
                error=f"HTTP request rejected: URL '{url}' is not localhost (external access disabled)",
                evidence=Evidence(
                    kind=EvidenceKind.PERMISSION_DENIED,
                    payload={"url": url[:100], "reason": "non-localhost URL rejected"},
                ),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        _log.debug(
            f"HTTP {method} {url[:100]}",
            extra={"mission_id": inp.mission_id, "method": method},
        )

        try:
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_SECONDS) as client:
                response = await client.request(
                    method=method,
                    url=url,
                    headers=headers,
                    json=body if isinstance(body, dict) else None,
                    content=body if isinstance(body, (str, bytes)) and not isinstance(body, dict) else None,
                )
        except httpx.TimeoutException:
            return ToolOutput(
                success=False,
                error=f"HTTP {method} {url} timed out after {_HTTP_TIMEOUT_SECONDS}s",
                evidence=Evidence(kind=EvidenceKind.TIMEOUT, payload={"url": url[:100], "method": method}),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )
        except httpx.ConnectError as exc:
            return ToolOutput(
                success=False,
                error=f"HTTP connection error: {exc}",
                evidence=Evidence(kind=EvidenceKind.FAILURE, payload={"url": url[:100], "error": str(exc)}),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )
        except Exception as exc:  # noqa: BLE001
            return ToolOutput(
                success=False,
                error=f"HTTP error: {exc}",
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        duration_ms = int(time.monotonic() * 1000) - start_ms
        is_success = 200 <= response.status_code < 300

        # Redact response body before logging
        try:
            response_text = redact(response.text[:2000])  # cap at 2 KB for logging
        except Exception:  # noqa: BLE001
            response_text = "(undecodable)"

        _log.info(
            f"HTTP {method} {url[:80]} → {response.status_code} ({duration_ms}ms)",
            extra={
                "mission_id": inp.mission_id,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )

        return ToolOutput(
            success=is_success,
            result={
                "status_code": response.status_code,
                "body": response_text,
                "headers": dict(response.headers),
                "latency_ms": duration_ms,
            },
            evidence=Evidence(
                kind=EvidenceKind.SUCCESS if is_success else EvidenceKind.FAILURE,
                payload={"status_code": response.status_code, "url": url[:100]},
            ),
            error=None if is_success else f"HTTP {response.status_code}: {response.reason_phrase}",
            duration_ms=duration_ms,
        )
