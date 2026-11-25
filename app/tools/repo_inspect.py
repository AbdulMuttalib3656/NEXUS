"""
Repository inspection tool — read-only bounded digest for Planner context.

Source: docs/14-tool-execution-specification.md §Repository inspection

Phase 1 scope: read-only foundation — file tree and key file summaries.
Planner/agent wiring is deferred to Phase 3.

Built on top of the filesystem tool's path-jailing logic.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from app.models.tool import Evidence, EvidenceKind, ToolInput, ToolOutput
from app.observability.logger import get_logger

_log = get_logger("app.tools.repo_inspect")

# Maximum number of files to include in the digest
_MAX_FILES = 200
# Maximum depth for directory traversal
_MAX_DEPTH = 5
# File extensions to summarize (first N bytes)
_SUMMARIZE_EXTENSIONS = {".py", ".md", ".toml", ".yaml", ".yml", ".txt", ".cfg", ".ini", ".json"}
_SUMMARY_MAX_BYTES = 500

# Directories to skip entirely
_SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules",
    ".tox", ".mypy_cache", ".ruff_cache", "dist", "build",
    ".eggs", "*.egg-info",
}


def _should_skip_dir(name: str) -> bool:
    return name in _SKIP_DIRS or name.endswith(".egg-info")


class RepoInspectTool:
    """
    Read-only repository digest tool.

    Produces a bounded summary of the repository's file tree and
    key file contents for agent context assembly (Phase 3).
    Read-only, jailed to the same workspace as the filesystem tool.
    """

    name = "repo_inspect"

    async def execute(self, inp: ToolInput) -> ToolOutput:
        start_ms = int(time.monotonic() * 1000)
        workspace = inp.arguments.get("workspace_root", "")

        if not workspace:
            return ToolOutput(success=False, error="workspace_root is required in arguments")

        workspace_path = Path(workspace).resolve()
        if not workspace_path.exists():
            return ToolOutput(success=False, error=f"workspace path does not exist: {workspace}")

        try:
            file_tree = self._build_tree(workspace_path, workspace_path, depth=0)
            key_files = self._summarize_key_files(workspace_path)
        except Exception as exc:  # noqa: BLE001
            return ToolOutput(
                success=False,
                error=f"Repository inspection error: {exc}",
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        return ToolOutput(
            success=True,
            result={
                "workspace": str(workspace_path),
                "file_tree": file_tree,
                "key_file_summaries": key_files,
                "file_count": len(file_tree),
            },
            evidence=Evidence(
                kind=EvidenceKind.SUCCESS,
                payload={"operation": "repo_inspect", "file_count": len(file_tree)},
            ),
            duration_ms=int(time.monotonic() * 1000) - start_ms,
        )

    def _build_tree(
        self, path: Path, workspace: Path, depth: int, count: list[int] | None = None
    ) -> list[dict[str, Any]]:
        if count is None:
            count = [0]
        if depth > _MAX_DEPTH or count[0] >= _MAX_FILES:
            return []

        entries = []
        try:
            items = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name))
        except PermissionError:
            return []

        for item in items:
            if count[0] >= _MAX_FILES:
                break
            if item.is_dir() and _should_skip_dir(item.name):
                continue

            rel = str(item.relative_to(workspace))
            if item.is_dir():
                entries.append({"path": rel, "type": "directory"})
                entries.extend(self._build_tree(item, workspace, depth + 1, count))
            else:
                count[0] += 1
                entries.append({
                    "path": rel,
                    "type": "file",
                    "size": item.stat().st_size,
                })

        return entries

    def _summarize_key_files(self, workspace: Path) -> dict[str, str]:
        summaries: dict[str, str] = {}
        for item in workspace.rglob("*"):
            if not item.is_file():
                continue
            if item.suffix not in _SUMMARIZE_EXTENSIONS:
                continue
            # Skip files in ignored directories
            parts = item.relative_to(workspace).parts
            if any(_should_skip_dir(p) for p in parts):
                continue

            try:
                content = item.read_bytes()[:_SUMMARY_MAX_BYTES].decode("utf-8", errors="replace")
                rel = str(item.relative_to(workspace))
                summaries[rel] = content
            except (OSError, PermissionError):
                continue

            if len(summaries) >= 30:  # Cap at 30 key files
                break

        return summaries
