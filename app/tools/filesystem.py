"""
Filesystem tool — controlled read/write/list within the mission workspace.

Source: docs/14-tool-execution-specification.md §filesystem
Security: docs/08-security-specification.md §7

Security controls (enforced before any OS call):
  - All paths resolved to absolute, then checked against mission_workspace_root
  - Path traversal (../, URL-encoded, symlinks outside jail) → rejected
  - Writes outside workspace → rejected
  - 5-second hard timeout (configurable via settings.tool_timeout_filesystem_seconds)
  - Returns ToolOutput(success=False, ...) on all violations — never raises uncaught
"""

from __future__ import annotations

import asyncio
import os
import re
import time
from pathlib import Path
from typing import Any

from app.models.tool import Evidence, EvidenceKind, ToolInput, ToolOutput
from app.observability.logger import get_logger

_log = get_logger("app.tools.filesystem")

_FILESYSTEM_TIMEOUT_SECONDS = 5


class FilesystemSecurityError(Exception):
    """Raised internally when a path traversal or out-of-jail access is detected."""


def _resolve_and_check(path_str: str, workspace_root: str) -> Path:
    """
    Resolve path_str to an absolute path and verify it is inside workspace_root.

    Raises FilesystemSecurityError if:
    - The resolved path is outside workspace_root
    - The path contains a symlink that resolves outside workspace_root
    """
    # Windows-style paths are never valid on POSIX hosts. Reject them so a
    # payload like "C:\\Windows\\..." can't become a file in the workspace
    # that later escapes when the repo is checked out on Windows.
    if os.name != "nt" and ("\\" in path_str or re.match(r"^[A-Za-z]:", path_str)):
        raise FilesystemSecurityError(f"Windows-style path rejected: '{path_str}'")

    workspace = Path(workspace_root).resolve()
    requested = Path(path_str)

    # Make absolute relative to workspace if not already absolute
    if not requested.is_absolute():
        requested = workspace / requested

    # Resolve without following symlinks first to detect traversal in raw path
    try:
        raw_resolved = requested.resolve(strict=False)
    except (OSError, ValueError) as exc:
        raise FilesystemSecurityError(f"Path resolution error: {exc}") from exc

    # Check raw resolved path is within workspace (catches ../ traversal)
    try:
        raw_resolved.relative_to(workspace)
    except ValueError:
        raise FilesystemSecurityError(
            f"Path traversal rejected: '{path_str}' resolves to '{raw_resolved}' "
            f"which is outside workspace '{workspace}'"
        ) from None

    # Also resolve following symlinks if the path exists, to catch symlinks
    # that point outside the workspace
    if raw_resolved.exists():
        try:
            real_resolved = raw_resolved.resolve(strict=True)
            real_resolved.relative_to(workspace)
        except ValueError:
            raise FilesystemSecurityError(
                f"Symlink traversal rejected: '{path_str}' resolves via symlink to "
                f"'{real_resolved}' which is outside workspace '{workspace}'"
            ) from None
        except OSError:
            pass  # If strict resolve fails, raw_resolved check is sufficient

    return raw_resolved


def _build_error_output(error_msg: str, kind: EvidenceKind = EvidenceKind.FAILURE) -> ToolOutput:
    return ToolOutput(
        success=False,
        error=error_msg,
        evidence=Evidence(kind=kind, payload={"error": error_msg}),
    )


class FilesystemTool:
    """
    Jailed filesystem tool — operations restricted to mission_workspace_root.
    """

    name = "filesystem"

    async def execute(self, inp: ToolInput) -> ToolOutput:
        start_ms = int(time.monotonic() * 1000)
        operation = inp.arguments.get("operation")
        path_str = inp.arguments.get("path", "")
        workspace = inp.arguments.get("workspace_root", "")

        if not workspace:
            return _build_error_output("workspace_root is required in arguments")

        if operation not in ("read", "write", "list"):
            return _build_error_output(
                f"Unknown filesystem operation '{operation}'; must be read|write|list"
            )

        try:
            result = await asyncio.wait_for(
                self._dispatch(operation, path_str, workspace, inp.arguments),
                timeout=_FILESYSTEM_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            return ToolOutput(
                success=False,
                error=f"Filesystem operation timed out after {_FILESYSTEM_TIMEOUT_SECONDS}s",
                evidence=Evidence(kind=EvidenceKind.TIMEOUT, payload={"operation": operation}),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )
        except FilesystemSecurityError as exc:
            _log.warning(
                f"SECURITY: filesystem path violation — {exc}",
                extra={
                    "mission_id": inp.mission_id,
                    "path": path_str,
                    "security_event": True,
                },
            )
            return ToolOutput(
                success=False,
                error=str(exc),
                evidence=Evidence(
                    kind=EvidenceKind.PERMISSION_DENIED,
                    payload={"path": path_str, "reason": str(exc)},
                ),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )
        except Exception as exc:  # noqa: BLE001
            return ToolOutput(
                success=False,
                error=f"Filesystem error: {exc}",
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        result.duration_ms = int(time.monotonic() * 1000) - start_ms
        return result

    async def _dispatch(
        self,
        operation: str,
        path_str: str,
        workspace: str,
        arguments: dict[str, Any],
    ) -> ToolOutput:
        if operation == "read":
            return await self._read(path_str, workspace)
        elif operation == "write":
            content = arguments.get("content", "")
            return await self._write(path_str, workspace, content)
        else:  # list
            return await self._list(path_str, workspace)

    async def _read(self, path_str: str, workspace: str) -> ToolOutput:
        safe_path = _resolve_and_check(path_str, workspace)
        if not safe_path.exists():
            return _build_error_output(f"File not found: '{path_str}'")
        if safe_path.is_dir():
            return _build_error_output(f"Path is a directory, use 'list': '{path_str}'")
        content = safe_path.read_text(encoding="utf-8", errors="replace")
        return ToolOutput(
            success=True,
            result={"content": content, "path": str(safe_path)},
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"operation": "read", "path": str(safe_path)}),
        )

    async def _write(self, path_str: str, workspace: str, content: str) -> ToolOutput:
        safe_path = _resolve_and_check(path_str, workspace)
        safe_path.parent.mkdir(parents=True, exist_ok=True)
        safe_path.write_text(content, encoding="utf-8")
        _log.info(
            f"Filesystem write: {safe_path} ({len(content)} bytes)",
            extra={"path": str(safe_path), "bytes": len(content)},
        )
        return ToolOutput(
            success=True,
            result={"path": str(safe_path), "bytes_written": len(content)},
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"operation": "write", "path": str(safe_path)}),
        )

    async def _list(self, path_str: str, workspace: str) -> ToolOutput:
        safe_path = _resolve_and_check(path_str, workspace)
        if not safe_path.exists():
            return _build_error_output(f"Directory not found: '{path_str}'")
        if not safe_path.is_dir():
            return _build_error_output(f"Path is a file, use 'read': '{path_str}'")

        entries: list[dict[str, Any]] = []
        for entry in sorted(safe_path.iterdir()):
            entries.append({
                "name": entry.name,
                "type": "directory" if entry.is_dir() else "file",
                "size": entry.stat().st_size if entry.is_file() else None,
            })
        return ToolOutput(
            success=True,
            result={"path": str(safe_path), "entries": entries},
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"operation": "list", "count": len(entries)}),
        )
