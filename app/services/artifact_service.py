"""Artifact inspection service for NEXUS missions.

Resolves the actual project workspace/repository associated with a mission and
provides secure, read-only file listing and content retrieval.

Security design:
  - Workspace path is NEVER supplied by the client - always resolved from the
    server-side mission record.
  - File paths supplied by the client are resolved against the workspace using
    the same _resolve_and_check logic already used by the filesystem tool.
  - Secrets/hidden files (e.g. .env, .git/config, *.pem, *.key) are filtered.
  - Binary and excessively large files return a "not previewable" indicator.
  - Cross-mission access is structurally impossible: workspace is resolved
    per mission record, so Mission A cannot expose Mission B.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from app.observability.logger import get_logger
from app.tools.filesystem import FilesystemSecurityError, _resolve_and_check

_log = get_logger("app.services.artifact_service")

# Tunables
_MAX_FILE_SIZE_BYTES = 512 * 1024   # 512 KB
_MAX_LIST_ENTRIES = 500
_MAX_TREE_DEPTH = 8

_TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs",
    ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini",
    ".md", ".rst", ".txt",
    ".html", ".htm", ".css", ".scss", ".sass",
    ".sql", ".sh", ".bash", ".zsh",
    ".dockerfile", ".dockerignore", ".gitignore", ".gitattributes",
    ".xml", ".csv", ".tsv",
    ".rb", ".go", ".rs", ".java", ".kt", ".c", ".h", ".cpp", ".cs",
    ".tf", ".tfvars", ".hcl",
    ".r",
}

_TEXT_FILENAMES = {
    "dockerfile", "makefile", "procfile", "gemfile", "rakefile",
    "readme", "license", "authors", "changelog", "contributing",
    "justfile", "pipfile",
}

_EXCLUDED_DIRS = {
    ".git", "__pycache__", ".pytest_cache", ".ruff_cache",
    "node_modules", ".venv", "venv", ".tox", ".mypy_cache",
    "dist", "build", ".eggs",
    ".idea", ".vscode",
}


def _is_secret(name: str) -> bool:
    lower = name.lower()
    if lower in {".env", ".envrc", "secrets.yaml", "secrets.yml", "secrets.json",
                 ".netrc", ".npmrc", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}:
        return True
    if lower.startswith(".env") and lower not in (".env.example", ".env.sample"):
        return True
    suffix = Path(name).suffix.lower()
    if suffix in {".pem", ".key", ".p12", ".pfx", ".ppk"}:
        return True
    return False


def _is_excluded_dir(name: str) -> bool:
    return name in _EXCLUDED_DIRS or name.endswith(".egg-info")


def _is_text_file(path: Path) -> bool:
    name_lower = path.name.lower()
    stem_lower = path.stem.lower()
    if name_lower in _TEXT_FILENAMES or stem_lower in _TEXT_FILENAMES:
        return True
    suffix = path.suffix.lower()
    if not suffix:
        return stem_lower in _TEXT_FILENAMES
    return suffix in _TEXT_EXTENSIONS


def resolve_workspace(record: dict[str, Any]) -> Path | None:
    """Return best workspace Path from mission record, or None."""
    git_state = record.get("git_state") or {}
    ws = git_state.get("workspace_path")
    if ws and os.path.isdir(ws):
        return Path(ws)
    repo_src = record.get("repository_source") or {}
    src = repo_src.get("path")
    if src and os.path.isdir(src):
        return Path(src)
    return None


def _walk_tree(
    base: Path,
    root: Path,
    depth: int,
    entries: list[dict[str, Any]],
) -> None:
    if depth > _MAX_TREE_DEPTH or len(entries) >= _MAX_LIST_ENTRIES:
        return
    try:
        children = sorted(base.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    except PermissionError:
        return
    for child in children:
        if len(entries) >= _MAX_LIST_ENTRIES:
            break
        name = child.name
        if child.is_dir():
            if _is_excluded_dir(name):
                continue
            node: dict[str, Any] = {
                "type": "directory",
                "name": name,
                "path": str(child.relative_to(root)).replace("\\", "/"),
                "children": [],
            }
            entries.append(node)
            _walk_tree(child, root, depth + 1, node["children"])
        elif child.is_file():
            if _is_secret(name):
                continue
            try:
                size = child.stat().st_size
            except OSError:
                size = 0
            entries.append({
                "type": "file",
                "name": name,
                "path": str(child.relative_to(root)).replace("\\", "/"),
                "size": size,
                "text": _is_text_file(child),
            })


def get_artifact_tree(workspace: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    _walk_tree(workspace, workspace, depth=0, entries=entries)
    return entries


def get_file_content(workspace: Path, relative_path: str) -> dict[str, Any]:
    try:
        safe_path = _resolve_and_check(relative_path, str(workspace))
    except FilesystemSecurityError as exc:
        return {"path": relative_path, "name": "", "content": None,
                "previewable": False, "size": 0, "error": f"Access denied: {exc}"}

    if _is_secret(safe_path.name):
        return {"path": relative_path, "name": safe_path.name,
                "content": None, "previewable": False, "size": 0,
                "error": "This file type is not exposed for security reasons."}

    if not safe_path.exists():
        return {"path": relative_path, "name": safe_path.name,
                "content": None, "previewable": False, "size": 0,
                "error": "File not found."}

    if safe_path.is_dir():
        return {"path": relative_path, "name": safe_path.name,
                "content": None, "previewable": False, "size": 0,
                "error": "Path is a directory, not a file."}

    try:
        size = safe_path.stat().st_size
    except OSError:
        size = 0

    if size > _MAX_FILE_SIZE_BYTES:
        return {"path": relative_path, "name": safe_path.name,
                "content": None, "previewable": False, "size": size,
                "error": f"File too large to preview ({size // 1024} KB > 512 KB limit)."}

    if not _is_text_file(safe_path):
        return {"path": relative_path, "name": safe_path.name,
                "content": None, "previewable": False, "size": size,
                "error": "Binary or unsupported file type - not previewable."}

    try:
        content = safe_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"path": relative_path, "name": safe_path.name,
                "content": None, "previewable": False, "size": size,
                "error": f"Could not read file: {exc}"}

    return {
        "path": relative_path,
        "name": safe_path.name,
        "content": content,
        "previewable": True,
        "size": size,
        "error": None,
    }
